"""
Pydantic models for structured LLM outputs.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Literal


class IntentClassification(BaseModel):
    """Model for classifying user intent."""
    
    intent: Literal["workout_generation", "crud_operation", "unknown"] = Field(
        description="The intent of the user's request"
    )
    confidence: float = Field(
        ge=0.0, le=1.0,
        description="Confidence score for the intent classification (0.0 to 1.0)"
    )
    reasoning: str = Field(
        description="Brief explanation of why this intent was chosen"
    )


class EquipmentInfo(BaseModel):
    """Information about a piece of equipment."""
    
    type: str = Field(description="Type of equipment (e.g., 'pull-up bar', 'dumbbells', 'kettlebells')")
    weight: Optional[float] = Field(default=None, description="Weight of the equipment in kg")
    max_weight: Optional[float] = Field(default=None, description="Maximum weight that can be set for this equipment in kg")


class LocationInfo(BaseModel):
    """Information about a location."""
    
    name: str = Field(description="Name of the location")
    type: Optional[str] = Field(default=None, description="Type of location (e.g., 'gym', 'street', 'wrestling gym')")
    equipment: Optional[List[EquipmentInfo]] = Field(default=None, description="List of equipment at this location")


class WorkoutPlanRequest(BaseModel):
    """Structured request for workout plan generation."""
    
    location_name: Optional[str] = Field(default=None, description="Name of the location for the workout")
    location_type: Optional[str] = Field(default=None, description="Type of location")
    equipment: Optional[List[EquipmentInfo]] = Field(default=None, description="Equipment available at the location")
    workout_type: Optional[str] = Field(default=None, description="Type of workout (e.g., 'jogging', 'strength workout', 'cardio')")
    requires_location_selection: bool = Field(
        default=False,
        description="Whether the user needs to select from existing locations"
    )
    requires_location_confirmation: bool = Field(
        default=False,
        description="Whether a new location/equipment was mentioned and needs user confirmation to add to DB"
    )
    new_location: Optional[LocationInfo] = Field(
        default=None,
        description="New location mentioned by user that may need to be added to DB"
    )


class WorkoutPlan(BaseModel):
    """Generated workout plan."""
    
    exercises: List[str] = Field(description="List of exercises for the workout session")
    workout_time: int = Field(description="Approximate time the workout will take in minutes")
    description: Optional[str] = Field(default=None, description="Additional description or notes about the workout")


class CRUDOperation(BaseModel):
    """Structured CRUD operation request."""
    
    operation: Literal["add", "update", "delete"] = Field(description="Type of CRUD operation")
    entity_type: Literal["user", "location", "equipment"] = Field(description="Type of entity to operate on")
    
    # User fields
    height: Optional[float] = Field(default=None, description="User height in cm")
    weight: Optional[float] = Field(default=None, description="User weight in kg")
    
    # Location fields
    location_name: Optional[str] = Field(default=None, description="Location name")
    location_type: Optional[str] = Field(default=None, description="Location type")
    
    # Equipment fields
    equipment_type: Optional[str] = Field(default=None, description="Equipment type")
    equipment_weight: Optional[float] = Field(default=None, description="Equipment weight")
    equipment_max_weight: Optional[float] = Field(default=None, description="Equipment max weight")
    equipment_location_name: Optional[str] = Field(
        default=None,
        description="Name of location where equipment is located"
    )
    
    # Validation
    is_valid: bool = Field(
        default=True,
        description="Whether the operation has all required fields"
    )
    validation_error: Optional[str] = Field(
        default=None,
        description="Error message if operation is invalid"
    )


class AgentState(BaseModel):
    """State maintained throughout the agent execution."""
    
    user_id: int = Field(description="Telegram user ID")
    user_db_id: Optional[int] = Field(default=None, description="Database user ID")
    user_input: str = Field(description="Original user input/prompt")
    intent: Optional[IntentClassification] = Field(default=None, description="Classified intent")
    
    # User data (automatically retrieved)
    user_height: Optional[float] = Field(default=None, description="User height in cm")
    user_weight: Optional[float] = Field(default=None, description="User weight in kg")
    user_locations: List[dict] = Field(default_factory=list, description="User's locations from DB")
    user_equipment: List[dict] = Field(default_factory=list, description="User's equipment from DB")
    
    # Workout generation state
    workout_request: Optional[WorkoutPlanRequest] = Field(default=None, description="Structured workout request")
    workout_plan: Optional[WorkoutPlan] = Field(default=None, description="Generated workout plan")
    selected_location_id: Optional[int] = Field(default=None, description="Selected location ID from user")
    
    # CRUD operation state
    crud_operation: Optional[CRUDOperation] = Field(default=None, description="Structured CRUD operation")
    crud_result: Optional[str] = Field(default=None, description="Result of CRUD operation")
    
    # Response state
    response_text: Optional[str] = Field(default=None, description="Text response to send to user")
    requires_keyboard: bool = Field(default=False, description="Whether response requires a keyboard")
    keyboard_type: Optional[str] = Field(default=None, description="Type of keyboard needed (e.g., 'location_selection', 'confirmation')")
    keyboard_data: Optional[dict] = Field(default=None, description="Data for keyboard generation")
    
    # Error handling
    error: Optional[str] = Field(default=None, description="Error message if something went wrong")
