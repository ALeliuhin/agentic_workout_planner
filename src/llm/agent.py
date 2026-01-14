"""
LangGraph-based agent for processing workout bot requests.

Flow:
1. Sanitize: Check if request is related to workouts or CRUD operations
2. Check Intent: Determine if request is workout generation or CRUD
3. Process: Provide locations and equipment context, execute appropriate tools
"""

from typing import TypedDict, Annotated, Literal
from typing_extensions import NotRequired
import json
import operator
import re

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from sqlalchemy.engine import Engine

from src.core import settings
from src.llm.models import (
    IntentClassification,
    WorkoutPlanRequest,
    WorkoutPlan,
    CRUDOperation,
    AgentState,
)
from src.llm.tools import create_crud_tools, create_workout_generation_tool
from src.db.repositories.user_repository import UserRepository
from src.db.repositories.location_repository import LocationRepository
from src.db.repositories.equipment_repository import EquipmentRepository


class GraphState(TypedDict):
    """State for the LangGraph agent."""
    user_id: int
    user_db_id: NotRequired[int]
    user_input: str
    messages: Annotated[list, operator.add]
    intent: NotRequired[str]
    
    # User data
    user_height: NotRequired[float]
    user_weight: NotRequired[float]
    user_locations: NotRequired[list]  # List of locations with their equipment
    locations_with_equipment: NotRequired[str]  # Formatted string for LLM context
    
    # Workout generation
    workout_request: NotRequired[dict]
    workout_plan: NotRequired[dict]
    selected_location_id: NotRequired[int | str]
    selected_location_equipment: NotRequired[list]  # Equipment for selected location
    
    # CRUD operation
    crud_result: NotRequired[str]
    pending_equipment_addition: NotRequired[dict]  # For location disambiguation
    ambiguous_locations: NotRequired[list]  # List of similar location names
    
    # Response
    response_text: NotRequired[str]
    requires_keyboard: NotRequired[bool]
    keyboard_type: NotRequired[str]
    keyboard_data: NotRequired[dict]
    
    # Error
    error: NotRequired[str]
    is_sanitized: NotRequired[bool]  # Whether request passed sanitization


def initialize_llm() -> ChatGoogleGenerativeAI:
    """Initialize Google Gemini LLM."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY must be set in environment variables")
    
    return ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.7,
    )


class WorkoutBotAgent:
    """LangGraph agent for processing workout bot requests."""
    
    # Predefined responses for non-workout/CRUD requests
    PREDEFINED_RESPONSES = {
        "greeting": "Hello! I'm your workout assistant. I can help you generate workout plans or manage your locations and equipment. What would you like to do?",
        "general": "I'm a workout assistant bot. I can help you with:\n• Generating workout plans\n• Managing your locations and equipment\n• Updating your fitness data\n\nWhat would you like to do?",
    }
    
    def __init__(self, engine: Engine):
        self.engine = engine
        self.llm = initialize_llm()
        self.user_repo = UserRepository(engine)
        self.location_repo = LocationRepository(engine)
        self.equipment_repo = EquipmentRepository(engine)
        
        # Build the graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state graph with clear flow."""
        workflow = StateGraph(GraphState)
        
        # Add nodes in order: Load -> Sanitize -> Check Intent -> Process -> Format
        workflow.add_node("load_user_data", self._load_user_data)
        workflow.add_node("sanitize", self._sanitize_request)
        workflow.add_node("check_intent", self._check_intent)
        workflow.add_node("handle_workout", self._handle_workout_generation)
        workflow.add_node("handle_crud", self._handle_crud_operation)
        workflow.add_node("handle_query", self._handle_query)
        workflow.add_node("execute_tools", self._execute_tools)
        workflow.add_node("format_response", self._format_response)
        
        # Set entry point
        workflow.set_entry_point("load_user_data")
        
        # Add edges
        workflow.add_edge("load_user_data", "sanitize")
        workflow.add_conditional_edges(
            "sanitize",
            self._route_after_sanitize,
            {
                "continue": "check_intent",
                "respond": "format_response",
            }
        )
        workflow.add_conditional_edges(
            "check_intent",
            self._route_after_intent,
            {
                "workout": "handle_workout",
                "crud": "handle_crud",
                "query": "handle_query",
            }
        )
        workflow.add_edge("handle_workout", "execute_tools")
        workflow.add_edge("handle_crud", "execute_tools")
        workflow.add_edge("handle_query", "format_response")
        workflow.add_edge("execute_tools", "format_response")
        workflow.add_edge("format_response", END)
        
        return workflow.compile()
    
    def _load_user_data(self, state: GraphState) -> GraphState:
        """Load user data from database, including locations with their equipment."""
        try:
            tg_id = state["user_id"]
            user = self.user_repo.get_by_tg_id(tg_id)
            
            if not user:
                # Create user if doesn't exist
                user, _ = self.user_repo.get_or_create(tg_id, None)
            
            state["user_db_id"] = user.id
            state["user_height"] = getattr(user, "height", None)
            state["user_weight"] = getattr(user, "weight", None)
            
            # Load locations
            locations = self.location_repo.get_by_user_id(user.id)
            
            # Load all equipment for the user
            all_equipment = self.equipment_repo.get_by_user_id(user.id)
            
            # Group equipment by location_id
            equipment_by_location = {}
            for eq in all_equipment:
                loc_id = eq.location_id
                if loc_id not in equipment_by_location:
                    equipment_by_location[loc_id] = []
                equipment_by_location[loc_id].append({
                    "id": eq.id,
                    "type": eq.type,
                    "weight": getattr(eq, "weight", None),
                    "max_weight": getattr(eq, "max_weight", None)
                })
            
            # Build locations list with their equipment
            locations_with_equipment = []
            for loc in locations:
                loc_equipment = equipment_by_location.get(loc.id, [])
                locations_with_equipment.append({
                    "id": loc.id,
                    "name": loc.name,
                    "type": getattr(loc, "type", None),
                    "equipment": loc_equipment
                })
            
            state["user_locations"] = locations_with_equipment
            
            # Format locations and equipment for LLM context
            context_lines = []
            if locations_with_equipment:
                context_lines.append("Available locations and equipment:")
                for loc in locations_with_equipment:
                    loc_str = f"- {loc['name']}"
                    if loc.get("type"):
                        loc_str += f" (type: {loc['type']})"
                    context_lines.append(loc_str)
                    if loc.get("equipment"):
                        for eq in loc["equipment"]:
                            eq_str = f"  • {eq['type']}"
                            if eq.get("weight"):
                                eq_str += f" (weight: {eq['weight']}kg)"
                            if eq.get("max_weight"):
                                eq_str += f" (max: {eq['max_weight']}kg)"
                            context_lines.append(eq_str)
                    else:
                        context_lines.append("  • No equipment recorded")
            else:
                context_lines.append("No locations or equipment recorded yet.")
            
            state["locations_with_equipment"] = "\n".join(context_lines)
            
            return state
        except Exception as e:
            state["error"] = f"Error loading user data: {str(e)}"
            return state
    
    def _sanitize_request(self, state: GraphState) -> GraphState:
        """
        Step 1: Sanitize - Check if request is related to workouts, CRUD operations, or queries.
        Uses LLM to understand the request intent, not keyword matching.
        """
        try:
            user_input = state["user_input"]
            locations_context = state.get("locations_with_equipment", "")
            
            # Use LLM to determine if request is valid
            prompt = f"""Determine if the user's request is related to:
1. Workout generation (generating workout plans, exercise recommendations)
2. CRUD operations (adding, updating, deleting locations, equipment, or user data like height/weight)
3. Queries (viewing/showing/listing their data: locations, equipment, height, weight)
4. Greetings (hello, hi, etc.)
5. None of the above (general chat, unrelated requests)

User request: "{user_input}"

Available locations and equipment:
{locations_context}

Respond with ONE word:
- "valid" if the request is related to workouts, CRUD, queries, or greetings
- "invalid" if the request is unrelated or unclear

If it's a greeting, respond with "greeting" instead."""
            
            response = self.llm.invoke(prompt)
            result = response.content.strip().lower()
            
            if "greeting" in result:
                state["is_sanitized"] = False
                state["response_text"] = self.PREDEFINED_RESPONSES["greeting"]
                state["requires_keyboard"] = False
                return state
            
            if "invalid" in result:
                state["is_sanitized"] = False
                state["response_text"] = "I'm sorry, I can only help you with workout plans and managing your locations, equipment, and fitness data. What would you like to do?"
                state["requires_keyboard"] = False
                return state
            
            # Valid request - continue processing
            state["is_sanitized"] = True
            return state
        except Exception as e:
            state["error"] = f"Error sanitizing request: {str(e)}"
            state["is_sanitized"] = True  # Continue processing on error
            return state
    
    def _route_after_sanitize(self, state: GraphState) -> Literal["continue", "respond"]:
        """Route after sanitization - continue if sanitized, respond if not."""
        if state.get("is_sanitized", True):
            return "continue"
        return "respond"
    
    def _check_intent(self, state: GraphState) -> GraphState:
        """
        Step 2: Check Intent - Determine if request is workout generation or CRUD.
        Provide locations and equipment context to LLM for better understanding.
        """
        try:
            user_input = state["user_input"]
            locations_context = state.get("locations_with_equipment", "")
            
            # Use LLM to classify intent with context
            prompt = f"""Classify the user's intent. The user has the following locations and equipment:

{locations_context}

User request: "{user_input}"

Classify as:
- "workout_generation" if the user wants to generate a workout plan or get exercise recommendations
- "crud_operation" if the user wants to add, update, delete, or modify their data (locations, equipment, weight, height)
- "query" if the user wants to view/show/see/list their data (locations, equipment, height, weight, data)

Return only one word: "workout_generation", "crud_operation", or "query"."""
            
            response = self.llm.invoke(prompt)
            intent_text = response.content.strip().lower()
            
            # Parse intent from LLM response
            if "workout" in intent_text:
                state["intent"] = "workout_generation"
            elif "crud" in intent_text:
                state["intent"] = "crud_operation"
            elif "query" in intent_text:
                state["intent"] = "query"
            else:
                # Default to query if unclear
                state["intent"] = "query"
            
            # Initialize messages for tool execution
            state["messages"] = [HumanMessage(content=user_input)]
            
            return state
        except Exception as e:
            state["error"] = f"Error checking intent: {str(e)}"
            state["intent"] = "workout_generation"  # Default
            return state
    
    def _route_after_intent(self, state: GraphState) -> Literal["workout", "crud", "query"]:
        """Route to appropriate handler based on intent."""
        intent = state.get("intent", "query")
        if intent == "crud_operation":
            return "crud"
        elif intent == "query":
            return "query"
        return "workout"
    
    def _handle_workout_generation(self, state: GraphState) -> GraphState:
        """
        Handle workout generation request.
        LLM should see all locations and equipment to select the best match.
        """
        try:
            user_input = state["user_input"]
            locations_with_equipment = state.get("user_locations", [])
            locations_context = state.get("locations_with_equipment", "")
            selected_location_id = state.get("selected_location_id")
            
            # If location was pre-selected from keyboard
            if selected_location_id == "none":
                state["workout_request"] = {
                    "location_id": None,
                    "location_name": None,
                    "location_type": None,
                    "equipment": [],
                }
                return state
            elif selected_location_id:
                # Find selected location
                selected_location = next(
                    (loc for loc in locations_with_equipment if loc["id"] == selected_location_id),
                    None
                )
                if selected_location:
                    state["workout_request"] = {
                        "location_id": selected_location["id"],
                        "location_name": selected_location["name"],
                        "location_type": selected_location.get("type"),
                        "equipment": selected_location.get("equipment", []),
                    }
                    state["selected_location_equipment"] = selected_location.get("equipment", [])
                    return state
            
            # Use LLM to select the best matching location and extract workout details
            prompt = f"""You are helping a user generate a workout plan. The user has the following locations and equipment:

                {locations_context}

                User request: "{user_input}"

                Your task:
                1. Select the most appropriate location based on the user's description (e.g., if they say "street workout spot near my university" and there's a location named "workout spot near uni", select that one)
                2. Extract workout details (workout type, duration preferences, etc.)

                Return a JSON object with:
                - "location_id": the ID of the selected location (or null if no location matches or user doesn't want to use a location)
                - "location_name": the name of the selected location (or null)
                - "location_type": the type of the selected location (or null)
                - "workout_type": type of workout requested (e.g., "strength", "cardio", "full body", or null)
                - "requires_location_selection": true if user has locations but none were clearly specified

                Only return valid JSON, no other text."""
                            
            try:
                response = self.llm.invoke(prompt)
                # Try to extract JSON from response
                content = response.content.strip()
                if "```json" in content:
                    content = content.split("```json")[1].split("```")[0].strip()
                elif "```" in content:
                    content = content.split("```")[1].split("```")[0].strip()
                
                # Find JSON object
                start = content.find("{")
                end = content.rfind("}") + 1
                if start >= 0 and end > start:
                    json_str = content[start:end]
                    workout_request = json.loads(json_str)
                else:
                    raise ValueError("No JSON found in response")
            except Exception as e:
                # Fallback: try structured output
                try:
                    structured_llm = self.llm.with_structured_output(WorkoutPlanRequest)
                    workout_request_obj = structured_llm.invoke(prompt)
                    workout_request = workout_request_obj.model_dump()
                except:
                    workout_request = {"location_id": None, "location_name": None, "workout_type": None, "requires_location_selection": False}
            
            # If location was selected (by ID or name), find it and get equipment
            location_id = workout_request.get("location_id")
            location_name = workout_request.get("location_name")
            
            selected_location = None
            if location_id:
                # Try to find by ID first
                selected_location = next(
                    (loc for loc in locations_with_equipment if loc["id"] == location_id),
                    None
                )
            
            if not selected_location and location_name:
                # Try to find by name (case-insensitive, partial match)
                location_name_lower = location_name.lower().strip()
                for loc in locations_with_equipment:
                    if location_name_lower in loc["name"].lower() or loc["name"].lower() in location_name_lower:
                        selected_location = loc
                        break
            
            if selected_location:
                workout_request["location_id"] = selected_location["id"]
                workout_request["location_name"] = selected_location["name"]
                workout_request["location_type"] = selected_location.get("type")
                workout_request["equipment"] = selected_location.get("equipment", [])
                state["selected_location_equipment"] = selected_location.get("equipment", [])
            
            # Check if location selection is needed
            if workout_request.get("requires_location_selection") and locations_with_equipment:
                state["requires_keyboard"] = True
                state["keyboard_type"] = "location_selection"
                state["keyboard_data"] = {"locations": [
                    {"id": loc["id"], "name": loc["name"], "type": loc.get("type")}
                    for loc in locations_with_equipment
                ]}
                state["response_text"] = "Which location would you like to use for your workout?"
                return state
            
            state["workout_request"] = workout_request
            return state
        except Exception as e:
            state["error"] = f"Error handling workout generation: {str(e)}"
            return state
    
    def _find_similar_locations(self, location_name: str, locations: list) -> list:
        """
        Find locations with similar names to the given location name.
        Returns list of matching locations.
        """
        location_name_lower = location_name.lower().strip()
        similar = []
        
        for loc in locations:
            loc_name = loc["name"].lower()
            # Check if location name contains the search term or vice versa
            if location_name_lower in loc_name or loc_name in location_name_lower:
                # Check if it's not an exact match (exact matches don't need disambiguation)
                if location_name_lower != loc_name:
                    similar.append(loc)
        
        return similar
    
    def _handle_crud_operation(self, state: GraphState) -> GraphState:
        """
        Handle CRUD operation request.
        LLM should see all locations and equipment for context.
        Checks for ambiguous location names when adding equipment.
        """
        user_input = state["user_input"]
        locations_with_equipment = state.get("user_locations", [])
        locations_context = state.get("locations_with_equipment", "")
        
        # Check if this is an equipment addition request with a potentially ambiguous location
        # Use LLM to extract location name and equipment from the request
        extract_prompt = f"""Extract information from this request: "{user_input}"

If the user is adding equipment to a location, extract:
- location_name: the location name mentioned
- equipment_list: list of equipment being added (each with type, optional weight, optional max_weight)

If it's not an equipment addition, respond with "not_equipment_addition".

Return JSON format:
{{
    "is_equipment_addition": true/false,
    "location_name": "string or null",
    "equipment_list": [{{"type": "string", "weight": number or null, "max_weight": number or null}}] or null
}}"""
        
        try:
            structured_llm = self.llm.with_structured_output(dict)
            extraction = structured_llm.invoke(extract_prompt)
            
            # Try to parse as dict if it's a Pydantic model
            if hasattr(extraction, 'model_dump'):
                extraction = extraction.model_dump()
            elif isinstance(extraction, str):
                import json
                extraction = json.loads(extraction)
            
            if extraction.get("is_equipment_addition") and extraction.get("location_name"):
                location_name = extraction["location_name"]
                equipment_list = extraction.get("equipment_list", [])
                
                # Find similar locations
                similar_locations = self._find_similar_locations(location_name, locations_with_equipment)
                
                if len(similar_locations) > 1:
                    # Multiple similar locations found - need disambiguation
                    state["requires_keyboard"] = True
                    state["keyboard_type"] = "location_disambiguation"
                    state["keyboard_data"] = {
                        "locations": [
                            {"id": loc["id"], "name": loc["name"], "type": loc.get("type")}
                            for loc in similar_locations
                        ],
                        "equipment_list": equipment_list,
                        "original_user_input": user_input
                    }
                    state["response_text"] = "Which location would you like to add the equipment to?"
                    state["pending_equipment_addition"] = {
                        "location_name": location_name,
                        "equipment_list": equipment_list,
                        "original_user_input": user_input
                    }
                    return state
        except Exception as e:
            # If extraction fails, continue with normal CRUD flow
            pass
        
        # Add system message with locations and equipment context
        system_message = f"""You are a workout assistant helping the user manage their data.

The user has the following locations and equipment:

{locations_context}

Execute the requested operation (add, update, or delete) using the available tools. 

IMPORTANT RULES:
1. When the user refers to a location, use the location NAME (not ID) to find the best match. Never mention location IDs to the user - only use location names.
2. When adding a location with equipment in one request (e.g., "add wrestling gym, there I have deadlift bar (260 kg max)"), you MUST:
   - First call add_location with the location name and type
   - Then call add_equipment for EACH piece of equipment mentioned, using the location name
   - Extract max_weight from phrases like "at most X kg", "max X kg", "X kg at most", "X kg max"
   - Extract weight from phrases like "X kg" when it's not clearly a max weight
3. Equipment type names should be normalized (e.g., "squat rag" should be "squat rack", "deadlift bar" is correct, "bench press bar" is correct)
4. Always use location names, never location IDs, in all tool calls.
5. If a location name is ambiguous or unclear, reject the request and explain what the bot can do. Never ask questions."""
        
        state["messages"].append(SystemMessage(content=system_message))
        return state
    
    def _handle_query(self, state: GraphState) -> GraphState:
        """
        Handle query requests (show/view/list data).
        Format responses directly from loaded data without using tools.
        """
        try:
            user_input = state["user_input"].lower()
            locations_with_equipment = state.get("user_locations", [])
            user_height = state.get("user_height")
            user_weight = state.get("user_weight")
            
            sections = []
            
            # Check what user wants to see
            if "location" in user_input:
                if locations_with_equipment:
                    loc_section = ["<b>Your locations:</b>"]
                    for loc in locations_with_equipment:
                        loc_str = f"• {loc['name']}"
                        if loc.get("type"):
                            loc_str += f" (type: {loc['type']})"
                        loc_section.append(loc_str)
                    sections.append("\n".join(loc_section))
                else:
                    sections.append("You don't have any locations stored yet.")
            
            if "equipment" in user_input or "equip" in user_input:
                # Check if user specified a location
                location_specified = False
                specified_location_name = None
                
                # Try to find location name in user input
                for loc in locations_with_equipment:
                    if loc["name"].lower() in user_input:
                        location_specified = True
                        specified_location_name = loc["name"]
                        break
                
                if location_specified:
                    # Show equipment for specific location
                    loc = next((l for l in locations_with_equipment if l["name"] == specified_location_name), None)
                    if loc:
                        eq_section = [f"<b>Equipment at {loc['name']}:</b>"]
                        if loc.get("equipment"):
                            for eq in loc["equipment"]:
                                eq_str = f"  • {eq['type']}"
                                if eq.get("weight"):
                                    eq_str += f" (weight: {eq['weight']}kg)"
                                if eq.get("max_weight"):
                                    eq_str += f" (max: {eq['max_weight']}kg)"
                                eq_section.append(eq_str)
                        else:
                            eq_section.append("No equipment recorded at this location.")
                        sections.append("\n".join(eq_section))
                else:
                    # Show all equipment grouped by location
                    if locations_with_equipment:
                        eq_section = ["<b>Your equipment:</b>"]
                        for loc in locations_with_equipment:
                            if loc.get("equipment"):
                                eq_section.append(f"\n{loc['name']}:")
                                for eq in loc["equipment"]:
                                    eq_str = f"  • {eq['type']}"
                                    if eq.get("weight"):
                                        eq_str += f" (weight: {eq['weight']}kg)"
                                    if eq.get("max_weight"):
                                        eq_str += f" (max: {eq['max_weight']}kg)"
                                    eq_section.append(eq_str)
                            else:
                                eq_section.append(f"\n{loc['name']}: No equipment recorded")
                        sections.append("\n".join(eq_section))
                    else:
                        sections.append("You don't have any equipment stored yet.")
            
            if "height" in user_input or "weight" in user_input or ("data" in user_input and ("my" in user_input or "show" in user_input)):
                data_section = ["<b>Your data:</b>"]
                if user_height:
                    data_section.append(f"• Height: {user_height} cm")
                else:
                    data_section.append("• Height: Not set")
                
                if user_weight:
                    data_section.append(f"• Weight: {user_weight} kg")
                else:
                    data_section.append("• Weight: Not set")
                sections.append("\n".join(data_section))
            
            if not sections:
                # Generic query - show everything
                all_sections = []
                
                # Data section
                data_section = ["<b>Your data:</b>"]
                if user_height or user_weight:
                    if user_height:
                        data_section.append(f"• Height: {user_height} cm")
                    if user_weight:
                        data_section.append(f"• Weight: {user_weight} kg")
                all_sections.append("\n".join(data_section))
                
                # Locations section
                if locations_with_equipment:
                    loc_section = ["<b>Your locations:</b>"]
                    for loc in locations_with_equipment:
                        loc_str = f"• {loc['name']}"
                        if loc.get("type"):
                            loc_str += f" (type: {loc['type']})"
                        loc_section.append(loc_str)
                    all_sections.append("\n".join(loc_section))
                
                sections = all_sections
            
            # Join sections with double newlines (empty line between sections)
            state["response_text"] = "\n\n".join(sections) if sections else "I'm not sure what you'd like to see. Try asking about your locations, equipment, or data."
            state["requires_keyboard"] = False
            
            return state
        except Exception as e:
            state["error"] = f"Error handling query: {str(e)}"
            return state
    
    async def _execute_tools(self, state: GraphState) -> GraphState:
        """
        Execute tools based on the current state.
        For workout generation: use only equipment from selected location + no-equipment exercises.
        For CRUD: use CRUD tools with location/equipment context.
        """
        try:
            user_db_id = state.get("user_db_id")
            if not user_db_id:
                state["error"] = "User database ID not found"
                return state
            
            intent = state.get("intent")
            
            if intent == "workout_generation":
                # Workout generation flow
                workout_req = state.get("workout_request", {})
                
                if not workout_req:
                    state["error"] = "No workout request found"
                    return state
                
                # Get equipment for selected location
                equipment_list = workout_req.get("equipment", [])
                equipment_types = [eq.get("type", "") for eq in equipment_list] if equipment_list else []
                equipment_info = ", ".join(equipment_types) if equipment_types else None
                
                # Build prompt for workout generation
                # Important: Only use exercises with available equipment OR no equipment required
                prompt = f"""Generate a workout plan.

                    Location: {workout_req.get('location_name', 'Not specified')}
                    Location Type: {workout_req.get('location_type', 'Not specified')}
                    Available Equipment: {equipment_info if equipment_info else 'None (bodyweight only)'}
                    Workout Type: {workout_req.get('workout_type', 'Not specified')}

                    IMPORTANT: Only include exercises that:
                    1. Use the available equipment listed above, OR
                    2. Require no equipment (bodyweight exercises like push-ups, squats, jumping jacks, burpees, planks, etc.)

                    Do NOT include exercises that require equipment not listed above."""
                
                # Generate workout plan
                workout_tools = create_workout_generation_tool(self.llm)
                workout_tool = workout_tools[0]
                
                try:
                    result = await workout_tool.ainvoke({
                        "location_name": workout_req.get("location_name"),
                        "location_type": workout_req.get("location_type"),
                        "equipment_info": equipment_info,
                        "workout_type": workout_req.get("workout_type"),
                    })
                    
                    # Parse result
                    try:
                        workout_data = json.loads(result)
                        state["workout_plan"] = workout_data
                    except:
                        # If result is not JSON, try to extract structured data
                        structured_llm = self.llm.with_structured_output(WorkoutPlan)
                        workout_plan_obj = await structured_llm.ainvoke(prompt)
                        state["workout_plan"] = workout_plan_obj.model_dump()
                except Exception as e:
                    state["error"] = f"Error generating workout: {str(e)}"
                
            elif intent == "crud_operation":
                # Check if we have pending equipment addition from disambiguation
                pending_equipment = state.get("pending_equipment_addition")
                selected_location_id = state.get("selected_location_id")
                
                if pending_equipment and selected_location_id:
                    # We have a disambiguated location - add equipment directly
                    locations_with_equipment = state.get("user_locations", [])
                    selected_location = next(
                        (loc for loc in locations_with_equipment if loc["id"] == selected_location_id),
                        None
                    )
                    
                    if selected_location:
                        equipment_list = pending_equipment.get("equipment_list", [])
                        if equipment_list:
                            crud_tools = create_crud_tools(self.engine, user_db_id)
                            tool_map = {tool.name: tool for tool in crud_tools}
                            add_equipment_tool = tool_map.get("add_equipment")
                            
                            if add_equipment_tool:
                                results = []
                                for eq in equipment_list:
                                    try:
                                        result = add_equipment_tool.invoke({
                                            "location_name": selected_location["name"],
                                            "equipment_type": eq.get("type", ""),
                                            "weight": eq.get("weight"),
                                            "max_weight": eq.get("max_weight")
                                        })
                                        results.append(result)
                                    except Exception as e:
                                        results.append(f"Error adding {eq.get('type', 'equipment')}: {str(e)}")
                                
                                # Format success message
                                if results:
                                    success_count = sum(1 for r in results if "Successfully" in r or "already exists" in r)
                                    if success_count == len(results):
                                        state["crud_result"] = f"Successfully added equipment to {selected_location['name']}."
                                    else:
                                        state["crud_result"] = "\n".join(results)
                                else:
                                    state["crud_result"] = "Equipment added successfully."
                                return state
                
                # Normal CRUD operation flow
                crud_tools = create_crud_tools(self.engine, user_db_id)
                llm_with_tools = self.llm.bind_tools(crud_tools)
                
                messages = state.get("messages", [])
                if not messages:
                    state["error"] = "No messages to process"
                    return state
                
                # Invoke LLM with tools
                response = await llm_with_tools.ainvoke(messages)
                
                # Execute tool calls if any
                if hasattr(response, "tool_calls") and response.tool_calls:
                    tool_map = {tool.name: tool for tool in crud_tools}
                    tool_results = []
                    
                    for tool_call in response.tool_calls:
                        if isinstance(tool_call, dict):
                            tool_name = tool_call.get("name")
                            tool_args = tool_call.get("args", {})
                        else:
                            tool_name = getattr(tool_call, "name", None)
                            tool_args = getattr(tool_call, "args", {})
                        
                        tool = tool_map.get(tool_name)
                        
                        if tool:
                            try:
                                import asyncio
                                if asyncio.iscoroutinefunction(tool.invoke):
                                    result = await tool.ainvoke(tool_args)
                                else:
                                    result = tool.invoke(tool_args)
                                tool_results.append(f"Tool {tool_name} result: {result}")
                            except Exception as e:
                                tool_results.append(f"Tool {tool_name} error: {str(e)}")
                    
                    # Add tool results and get final response
                    messages.append(response)
                    messages.append(HumanMessage(content="\n".join(tool_results)))
                    final_response = await llm_with_tools.ainvoke(messages)
                    
                    state["messages"] = messages
                    state["crud_result"] = final_response.content
                else:
                    # No tool calls, use direct response
                    state["crud_result"] = response.content
                    state["messages"].append(response)
            
            return state
        except Exception as e:
            state["error"] = f"Error executing tools: {str(e)}"
            return state
    
    def _format_response(self, state: GraphState) -> GraphState:
        """Format final response."""
        if state.get("error"):
            state["response_text"] = f"An error occurred: {state['error']}"
            state["requires_keyboard"] = False
            return state
        
        # If response_text already set (e.g., from sanitize or location selection), use it
        if state.get("response_text"):
            return state
        
        intent = state.get("intent")
        
        if intent == "workout_generation":
            if state.get("workout_plan"):
                workout = state["workout_plan"]
                exercises = workout.get("exercises", [])
                
                # Organize exercises by circuits
                circuits = {}
                warmup_exercises = []
                cooldown_exercises = []
                ungrouped_exercises = []
                
                for exercise in exercises:
                    exercise_lower = exercise.lower()
                    if exercise_lower.startswith("warm-up:") or exercise_lower.startswith("warmup:"):
                        warmup_exercises.append(exercise)
                    elif exercise_lower.startswith("cool-down:") or exercise_lower.startswith("cooldown:"):
                        cooldown_exercises.append(exercise)
                    elif "circuit" in exercise_lower:
                        # Extract circuit number and sets
                        circuit_match = re.search(r'circuit\s+(\d+)', exercise_lower)
                        sets_match = re.search(r'\((\d+)\s+sets?\)', exercise_lower)
                        
                        if circuit_match:
                            circuit_num = int(circuit_match.group(1))
                            num_sets = int(sets_match.group(1)) if sets_match else None
                            
                            if circuit_num not in circuits:
                                circuits[circuit_num] = {"sets": num_sets, "exercises": []}
                            
                            # Extract exercises from the circuit string
                            # Format: "Circuit 1 (3 sets): Exercise1, Exercise2, Exercise3"
                            exercise_part = re.sub(r'^circuit\s+\d+\s*\([^)]+\):\s*', '', exercise, flags=re.IGNORECASE).strip()
                            
                            # Split by comma to get individual exercises
                            exercise_items = [ex.strip() for ex in exercise_part.split(',')]
                            circuits[circuit_num]["exercises"].extend(exercise_items)
                        else:
                            ungrouped_exercises.append(exercise)
                    elif "round" in exercise_lower:
                        # Also support "Round" format for backward compatibility
                        round_match = re.search(r'round\s+(\d+)', exercise_lower)
                        sets_match = re.search(r'\((\d+)\s+sets?\)', exercise_lower)
                        
                        if round_match:
                            circuit_num = int(round_match.group(1))
                            num_sets = int(sets_match.group(1)) if sets_match else None
                            
                            if circuit_num not in circuits:
                                circuits[circuit_num] = {"sets": num_sets, "exercises": []}
                            
                            exercise_part = re.sub(r'^round\s+\d+\s*\([^)]+\):\s*', '', exercise, flags=re.IGNORECASE).strip()
                            exercise_items = [ex.strip() for ex in exercise_part.split(',')]
                            circuits[circuit_num]["exercises"].extend(exercise_items)
                        else:
                            ungrouped_exercises.append(exercise)
                    else:
                        ungrouped_exercises.append(exercise)
                
                # Build response
                response = f"Here's your workout plan:\n\n"
                
                # Warm-up section
                if warmup_exercises:
                    response += "Warm-up:\n"
                    for exercise in warmup_exercises:
                        # Remove "Warm-up:" prefix if present
                        exercise_clean = re.sub(r'^warm-up:\s*', '', exercise, flags=re.IGNORECASE).strip()
                        response += f"• {exercise_clean}\n"
                    response += "\n"
                
                # Circuits section
                if circuits:
                    for circuit_num in sorted(circuits.keys()):
                        circuit = circuits[circuit_num]
                        sets_info = f" ({circuit['sets']} sets)" if circuit['sets'] else ""
                        response += f"Circuit {circuit_num}{sets_info}:\n"
                        for exercise in circuit["exercises"]:
                            response += f"  • {exercise}\n"
                        response += "\n"
                
                # Ungrouped exercises (fallback if no circuits detected)
                if ungrouped_exercises and not circuits:
                    for i, exercise in enumerate(ungrouped_exercises, 1):
                        response += f"{i}. {exercise}\n"
                    response += "\n"
                
                # Cool-down section
                if cooldown_exercises:
                    response += "Cool-down:\n"
                    for exercise in cooldown_exercises:
                        # Remove "Cool-down:" prefix if present
                        exercise_clean = re.sub(r'^cool-down:\s*', '', exercise, flags=re.IGNORECASE).strip()
                        response += f"• {exercise_clean}\n"
                
                # Add description if available
                description = workout.get("description", "")
                if description:
                    response += f"\n{description}"
                
                state["response_text"] = response
                state["requires_keyboard"] = False
            elif state.get("requires_keyboard"):
                # Response already set in handle_workout
                pass
            else:
                state["response_text"] = "I need more information to generate your workout plan. Please specify a location or equipment."
        
        elif intent == "crud_operation":
            if state.get("crud_result"):
                state["response_text"] = state["crud_result"]
            else:
                state["response_text"] = "Operation completed successfully."
            state["requires_keyboard"] = False
        
        elif intent == "query":
            # Query responses are already formatted in _handle_query
            if not state.get("response_text"):
                state["response_text"] = "I'm not sure what you'd like to see. Try asking about your locations, equipment, or data."
            state["requires_keyboard"] = False
        
        else:
            state["response_text"] = "I'm not sure what you're asking for. Please try asking for a workout plan or to update your data."
            state["requires_keyboard"] = False
        
        return state
    
    async def process(self, user_id: int, user_input: str, selected_location_id: int | str = None, 
                     pending_equipment: dict = None) -> dict:
        """
        Process a user request.
        
        Args:
            user_id: Telegram user ID
            user_input: User's message text
            selected_location_id: Optional pre-selected location ID (for callback queries)
            pending_equipment: Optional dict with equipment to add when location is disambiguated
        
        Returns:
            Dictionary with response_text, requires_keyboard, keyboard_type, keyboard_data
        """
        initial_state = {
            "user_id": user_id,
            "user_input": user_input,
            "messages": [],
        }
        
        if selected_location_id:
            initial_state["selected_location_id"] = selected_location_id
        
        if pending_equipment:
            initial_state["pending_equipment_addition"] = pending_equipment
        
        # Run the graph
        final_state = await self.graph.ainvoke(initial_state)
        
        return {
            "response_text": final_state.get("response_text", "No response generated"),
            "requires_keyboard": final_state.get("requires_keyboard", False),
            "keyboard_type": final_state.get("keyboard_type"),
            "keyboard_data": final_state.get("keyboard_data"),
        }
