"""
LangGraph-based agent for processing workout bot requests.
"""

from typing import TypedDict, Annotated, Literal
from typing_extensions import NotRequired
import json
import operator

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
    user_locations: NotRequired[list]
    user_equipment: NotRequired[list]
    
    # Workout generation
    workout_request: NotRequired[dict]
    workout_plan: NotRequired[dict]
    selected_location_id: NotRequired[int]
    
    # CRUD operation
    crud_operation: NotRequired[dict]
    crud_result: NotRequired[str]
    
    # Response
    response_text: NotRequired[str]
    requires_keyboard: NotRequired[bool]
    keyboard_type: NotRequired[str]
    keyboard_data: NotRequired[dict]
    
    # Error
    error: NotRequired[str]


def initialize_llm() -> ChatGoogleGenerativeAI:
    """Initialize Google Gemini LLM."""
    if not settings.GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY must be set in environment variables")
    
    return ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        google_api_key=settings.GOOGLE_API_KEY,
        temperature=0.7,
    )


class WorkoutBotAgent:
    """LangGraph agent for processing workout bot requests."""
    
    def __init__(self, engine: Engine):
        self.engine = engine
        self.llm = initialize_llm()
        self.user_repo = UserRepository(engine)
        self.location_repo = LocationRepository(engine)
        self.equipment_repo = EquipmentRepository(engine)
        
        # Build the graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state graph."""
        workflow = StateGraph(GraphState)
        
        # Add nodes
        workflow.add_node("load_user_data", self._load_user_data)
        workflow.add_node("classify_intent", self._classify_intent)
        workflow.add_node("handle_workout", self._handle_workout_generation)
        workflow.add_node("handle_crud", self._handle_crud_operation)
        workflow.add_node("execute_tools", self._execute_tools)
        workflow.add_node("format_response", self._format_response)
        
        # Set entry point
        workflow.set_entry_point("load_user_data")
        
        # Add edges
        workflow.add_edge("load_user_data", "classify_intent")
        workflow.add_conditional_edges(
            "classify_intent",
            self._route_after_intent,
            {
                "workout": "handle_workout",
                "crud": "handle_crud",
                "unknown": "format_response",
            }
        )
        workflow.add_edge("handle_workout", "execute_tools")
        workflow.add_edge("handle_crud", "execute_tools")
        workflow.add_edge("execute_tools", "format_response")
        workflow.add_edge("format_response", END)
        
        return workflow.compile()
    
    def _load_user_data(self, state: GraphState) -> GraphState:
        """Load user data from database."""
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
            state["user_locations"] = [
                {
                    "id": loc.id,
                    "name": loc.name,
                    "type": getattr(loc, "type", None)
                }
                for loc in locations
            ]
            
            # Load equipment
            equipment = self.equipment_repo.get_by_user_id(user.id)
            state["user_equipment"] = [
                {
                    "id": eq.id,
                    "location_id": eq.location_id,
                    "type": eq.type,
                    "weight": getattr(eq, "weight", None),
                    "max_weight": getattr(eq, "max_weight", None)
                }
                for eq in equipment
            ]
            
            return state
        except Exception as e:
            state["error"] = f"Error loading user data: {str(e)}"
            return state
    
    def _classify_intent(self, state: GraphState) -> GraphState:
        """Classify user intent using LLM."""
        try:
            user_input = state["user_input"]
            user_data = {
                "height": state.get("user_height"),
                "weight": state.get("user_weight"),
                "locations": state.get("user_locations", []),
                "equipment": state.get("user_equipment", []),
            }
            
            prompt = f"""Classify the intent of the following user request.

                User request: "{user_input}"

                User data available:
                - Height: {user_data['height'] or 'Not set'} cm
                - Weight: {user_data['weight'] or 'Not set'} kg
                - Locations: {len(user_data['locations'])} locations
                - Equipment: {len(user_data['equipment'])} items

                Intent options:
                1. "workout_generation" - User wants to generate a workout plan
                2. "crud_operation" - User wants to add, update, or delete their data (height, weight, locations, equipment)
                3. "unknown" - Cannot determine intent

                Respond with JSON in this format:
                {{
                    "intent": "workout_generation" | "crud_operation" | "unknown",
                    "confidence": 0.0-1.0,
                    "reasoning": "brief explanation"
                }}"""
            
            structured_llm = self.llm.with_structured_output(IntentClassification)
            intent = structured_llm.invoke(prompt)
            
            state["intent"] = intent.intent
            state["messages"] = [HumanMessage(content=user_input)]
            
            return state
        except Exception as e:
            state["error"] = f"Error classifying intent: {str(e)}"
            state["intent"] = "unknown"
            return state
    
    def _route_after_intent(self, state: GraphState) -> Literal["workout", "crud", "unknown"]:
        """Route to appropriate handler based on intent."""
        intent = state.get("intent", "unknown")
        if intent == "workout_generation":
            return "workout"
        elif intent == "crud_operation":
            return "crud"
        else:
            return "unknown"
    
    def _handle_workout_generation(self, state: GraphState) -> GraphState:
        """Handle workout generation request."""
        try:
            user_input = state["user_input"]
            user_data = {
                "height": state.get("user_height"),
                "weight": state.get("user_weight"),
                "locations": state.get("user_locations", []),
                "equipment": state.get("user_equipment", []),
            }
            
            # Build context for LLM
            context_parts = [
                "User wants to generate a workout plan.",
                f"User input: {user_input}",
            ]
            
            if user_data["height"] and user_data["weight"]:
                context_parts.append(f"User: {user_data['weight']} kg, {user_data['height']} cm")
            
            if user_data["locations"]:
                context_parts.append(f"User has {len(user_data['locations'])} locations: {', '.join([loc['name'] for loc in user_data['locations']])}")
            
            context = "\n".join(context_parts)
            
            prompt = f"""Parse the workout generation request and extract structured information.

                {context}

                Extract:
                - Location name/type if mentioned
                - Equipment mentioned (type, weight, max_weight)
                - Workout type if specified
                - Whether user needs to select from existing locations
                - Whether a new location/equipment was mentioned that should be confirmed

                Respond with JSON matching this structure:
                {{
                    "location_name": "string or null",
                    "location_type": "string or null",
                    "equipment": [{{"type": "string", "weight": number or null, "max_weight": number or null}}] or null,
                    "workout_type": "string or null",
                    "requires_location_selection": boolean,
                    "requires_location_confirmation": boolean,
                    "new_location": {{"name": "string", "type": "string or null", "equipment": [...]}} or null
                }}"""
            
            structured_llm = self.llm.with_structured_output(WorkoutPlanRequest)
            workout_request = structured_llm.invoke(prompt)
            
            state["workout_request"] = workout_request.model_dump()
            
            # Check if location selection is needed
            if workout_request.requires_location_selection and user_data["locations"]:
                state["requires_keyboard"] = True
                state["keyboard_type"] = "location_selection"
                state["keyboard_data"] = {"locations": user_data["locations"]}
                state["response_text"] = "Which location would you like to use for your workout?"
                return state
            
            # Check if location confirmation is needed
            if workout_request.requires_location_confirmation and workout_request.new_location:
                state["requires_keyboard"] = True
                state["keyboard_type"] = "location_equipment_confirmation"
                state["keyboard_data"] = {
                    "location_name": workout_request.new_location.name,
                    "location_type": workout_request.new_location.type,
                    "equipment": [eq.model_dump() for eq in (workout_request.new_location.equipment or [])]
                }
                loc_desc = workout_request.new_location.name
                if workout_request.new_location.type:
                    loc_desc += f" ({workout_request.new_location.type})"
                state["response_text"] = f"Would you like to add {loc_desc} to your locations?"
                return state
            
            # Prepare for workout generation
            state["messages"].append(
                SystemMessage(content="Generate a workout plan based on the extracted information.")
            )
            
            return state
        except Exception as e:
            state["error"] = f"Error handling workout generation: {str(e)}"
            return state
    
    def _handle_crud_operation(self, state: GraphState) -> GraphState:
        """Handle CRUD operation request."""
        try:
            user_input = state["user_input"]
            user_data = {
                "height": state.get("user_height"),
                "weight": state.get("user_weight"),
                "locations": state.get("user_locations", []),
                "equipment": state.get("user_equipment", []),
            }
            
            prompt = f"""Parse the CRUD operation request and extract structured information.

                User request: "{user_input}"

                Current user data:
                - Height: {user_data['height'] or 'Not set'} cm
                - Weight: {user_data['weight'] or 'Not set'} kg
                - Locations: {json.dumps(user_data['locations'], indent=2)}
                - Equipment: {json.dumps(user_data['equipment'], indent=2)}

                Extract the operation details:
                - operation: "add" | "update" | "delete"
                - entity_type: "user" | "location" | "equipment"
                - Relevant fields based on entity_type

                Validate that all required fields are present. If not, set is_valid=false and provide validation_error.

                Respond with JSON matching this structure:
                {{
                    "operation": "add" | "update" | "delete",
                    "entity_type": "user" | "location" | "equipment",
                    "height": number or null,
                    "weight": number or null,
                    "location_name": "string or null",
                    "location_type": "string or null",
                    "equipment_type": "string or null",
                    "equipment_weight": number or null,
                    "equipment_max_weight": number or null,
                    "equipment_location_name": "string or null",
                    "is_valid": boolean,
                    "validation_error": "string or null"
                }}"""
            
            structured_llm = self.llm.with_structured_output(CRUDOperation)
            crud_op = structured_llm.invoke(prompt)
            
            state["crud_operation"] = crud_op.model_dump()
            
            # Validate operation
            if not crud_op.is_valid:
                state["response_text"] = f"Error: {crud_op.validation_error}"
                return state
            
            # Prepare tool call
            state["messages"].append(
                SystemMessage(content=f"Execute the {crud_op.operation} operation for {crud_op.entity_type}.")
            )
            
            return state
        except Exception as e:
            state["error"] = f"Error handling CRUD operation: {str(e)}"
            return state
    
    async def _execute_tools(self, state: GraphState) -> GraphState:
        """Execute tools based on the current state."""
        try:
            user_db_id = state.get("user_db_id")
            if not user_db_id:
                state["error"] = "User database ID not found"
                return state
            
            # Create tools
            crud_tools = create_crud_tools(self.engine, user_db_id)
            workout_tools = create_workout_generation_tool(self.llm)
            all_tools = crud_tools + workout_tools
            
            # Bind tools to LLM
            llm_with_tools = self.llm.bind_tools(all_tools)
            
            # Get the last message
            messages = state.get("messages", [])
            if not messages:
                state["error"] = "No messages to process"
                return state
            
            # Invoke LLM with tools (async)
            response = await llm_with_tools.ainvoke(messages)
            
            # Execute tool calls if any
            if hasattr(response, "tool_calls") and response.tool_calls:
                tool_map = {tool.name: tool for tool in all_tools}
                tool_results = []
                
                for tool_call in response.tool_calls:
                    # Handle different tool_call formats
                    if isinstance(tool_call, dict):
                        tool_name = tool_call.get("name")
                        tool_args = tool_call.get("args", {})
                    else:
                        tool_name = getattr(tool_call, "name", None)
                        tool_args = getattr(tool_call, "args", {})
                    
                    tool = tool_map.get(tool_name)
                    
                    if tool:
                        try:
                            # Check if tool is async
                            import asyncio
                            if asyncio.iscoroutinefunction(tool.invoke):
                                result = await tool.ainvoke(tool_args)
                            else:
                                result = tool.invoke(tool_args)
                            tool_results.append(f"Tool {tool_name} result: {result}")
                        except Exception as e:
                            tool_results.append(f"Tool {tool_name} error: {str(e)}")
                
                # Add tool results to messages
                messages.append(response)
                messages.append(HumanMessage(content="\n".join(tool_results)))
                
                # Get final response
                final_response = await llm_with_tools.ainvoke(messages)
                
                # Extract results based on intent
                if state.get("intent") == "workout_generation":
                    # Try to parse workout plan from response
                    try:
                        import json
                        content = final_response.content
                        if "{" in content and "}" in content:
                            # Extract JSON from response
                            start = content.find("{")
                            end = content.rfind("}") + 1
                            json_str = content[start:end]
                            workout_data = json.loads(json_str)
                            state["workout_plan"] = workout_data
                    except:
                        pass
                
                state["messages"] = messages
                state["crud_result"] = final_response.content if state.get("intent") == "crud_operation" else None
            else:
                # No tool calls, use direct response
                if state.get("intent") == "crud_operation":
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
            return state
        
        intent = state.get("intent")
        
        if intent == "workout_generation":
            if state.get("workout_plan"):
                workout = state["workout_plan"]
                response = f"Here's your workout plan:\n\n"
                response += f"Exercises:\n"
                for i, exercise in enumerate(workout.get("exercises", []), 1):
                    response += f"{i}. {exercise}\n"
                response += f"\nEstimated time: {workout.get('workout_time', 0)} minutes"
                if workout.get("description"):
                    response += f"\n\n{workout['description']}"
                state["response_text"] = response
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
        
        else:
            state["response_text"] = "I'm not sure what you're asking for. Please try asking for a workout plan or to update your data."
        
        return state
    
    async def process(self, user_id: int, user_input: str) -> dict:
        """
        Process a user request.
        
        Args:
            user_id: Telegram user ID
            user_input: User's message text
        
        Returns:
            Dictionary with response_text, requires_keyboard, keyboard_type, keyboard_data
        """
        initial_state = {
            "user_id": user_id,
            "user_input": user_input,
            "messages": [],
        }
        
        # Run the graph
        final_state = await self.graph.ainvoke(initial_state)
        
        return {
            "response_text": final_state.get("response_text", "No response generated"),
            "requires_keyboard": final_state.get("requires_keyboard", False),
            "keyboard_type": final_state.get("keyboard_type"),
            "keyboard_data": final_state.get("keyboard_data"),
        }
