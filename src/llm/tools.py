"""
LangChain tools for the workout bot agent.
"""

from typing import Optional, List
from langchain_core.tools import tool
from sqlalchemy.engine import Engine
from sqlalchemy.engine.result import Row

from src.db.repositories.user_repository import UserRepository
from src.db.repositories.location_repository import LocationRepository
from src.db.repositories.equipment_repository import EquipmentRepository


def create_crud_tools(engine: Engine, user_db_id: int) -> List:
    """
    Create CRUD operation tools for the agent.
    
    Args:
        engine: SQLAlchemy database engine
        user_db_id: Database user ID
    
    Returns:
        List of LangChain tools
    """
    user_repo = UserRepository(engine)
    location_repo = LocationRepository(engine)
    equipment_repo = EquipmentRepository(engine)
    
    @tool
    def update_user_data(height: Optional[float] = None, weight: Optional[float] = None) -> str:
        """
        Update user's height and/or weight.
        
        Args:
            height: User height in cm (optional)
            weight: User weight in kg (optional)
        
        Returns:
            Success message or error
        """
        try:
            result = user_repo.update(user_db_id, height=height, weight=weight)
            if result:
                updates = []
                if height is not None:
                    updates.append(f"height: {height} cm")
                if weight is not None:
                    updates.append(f"weight: {weight} kg")
                return f"Successfully updated user data: {', '.join(updates)}"
            return "No updates were made (no valid fields provided)"
        except Exception as e:
            return f"Error updating user data: {str(e)}"
    
    @tool
    def add_location(name: str, location_type: Optional[str] = None) -> str:
        """
        Add a new location for the user.
        
        Args:
            name: Name of the location
            location_type: Type of location (e.g., 'gym', 'street', 'wrestling gym')
        
        Returns:
            Success message or error
        """
        try:
            location, created = location_repo.get_or_create(user_db_id, name, location_type)
            if created:
                return f"Successfully added location '{name}'"
            else:
                return f"Location '{name}' already exists"
        except Exception as e:
            return f"Error adding location: {str(e)}"
    
    @tool
    def update_location(location_name: str, new_name: Optional[str] = None, location_type: Optional[str] = None) -> str:
        """
        Update an existing location by name.
        
        Args:
            location_name: Name of the location to update
            new_name: New name (optional)
            location_type: New type (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            result = location_repo.update(location.id, name=new_name, location_type=location_type)
            if result:
                updated_name = new_name if new_name else location_name
                return f"Successfully updated location '{updated_name}'"
            return "No updates were made"
        except Exception as e:
            return f"Error updating location: {str(e)}"
    
    @tool
    def delete_location(location_name: str) -> str:
        """
        Delete a location and all its equipment by name.
        
        Args:
            location_name: Name of the location to delete
        
        Returns:
            Success message or error
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            success = location_repo.delete(location.id)
            if success:
                return f"Successfully deleted location '{location_name}'"
            return f"Error: Could not delete location '{location_name}'"
        except Exception as e:
            return f"Error deleting location: {str(e)}"
    
    @tool
    def add_equipment(location_name: str, equipment_type: str, 
                     weight: Optional[float] = None, max_weight: Optional[float] = None) -> str:
        """
        Add equipment to a location by location name.
        
        Args:
            location_name: Name of the location
            equipment_type: Type of equipment (e.g., 'pull-up bar', 'dumbbells', 'deadlift bar', 'bench press bar', 'squat rack')
            weight: Weight of equipment in kg (optional)
            max_weight: Maximum weight for equipment in kg (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            equipment, created = equipment_repo.get_or_create(
                user_db_id, location.id, equipment_type, weight=weight, max_weight=max_weight
            )
            if created:
                return f"Successfully added equipment '{equipment_type}' to location '{location_name}'"
            else:
                return f"Equipment '{equipment_type}' already exists at location '{location_name}'"
        except Exception as e:
            return f"Error adding equipment: {str(e)}"
    
    @tool
    def update_equipment(location_name: str, equipment_type: str, weight: Optional[float] = None, 
                        max_weight: Optional[float] = None) -> str:
        """
        Update equipment properties by location name and equipment type.
        
        Args:
            location_name: Name of the location where equipment is located
            equipment_type: Type of equipment to update
            weight: New weight in kg (optional)
            max_weight: New max weight in kg (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            # Find equipment by location and type
            equipment = equipment_repo.get_by_user_location_and_type(user_db_id, location.id, equipment_type)
            if not equipment or equipment.user_id != user_db_id:
                return f"Error: Equipment '{equipment_type}' not found at location '{location_name}'"
            
            result = equipment_repo.update(equipment.id, weight=weight, max_weight=max_weight)
            if result:
                return f"Successfully updated equipment '{equipment_type}' at location '{location_name}'"
            return "No updates were made"
        except Exception as e:
            return f"Error updating equipment: {str(e)}"
    
    @tool
    def delete_equipment(location_name: str, equipment_type: str) -> str:
        """
        Delete equipment by location name and equipment type.
        
        Args:
            location_name: Name of the location where equipment is located
            equipment_type: Type of equipment to delete
        
        Returns:
            Success message or error
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            # Find equipment by location and type
            equipment = equipment_repo.get_by_user_location_and_type(user_db_id, location.id, equipment_type)
            if not equipment or equipment.user_id != user_db_id:
                return f"Error: Equipment '{equipment_type}' not found at location '{location_name}'"
            
            success = equipment_repo.delete(equipment.id)
            if success:
                return f"Successfully deleted equipment '{equipment_type}' from location '{location_name}'"
            return f"Error: Could not delete equipment '{equipment_type}' from location '{location_name}'"
        except Exception as e:
            return f"Error deleting equipment: {str(e)}"
    
    @tool
    def get_user_locations() -> str:
        """
        Get all locations associated with the user.
        
        Returns:
            Formatted string with locations information (no IDs)
        """
        try:
            locations = location_repo.get_by_user_id(user_db_id)
            if not locations:
                return "No locations found for user"
            
            location_lines = []
            for loc in locations:
                loc_str = f"• {loc.name}"
                if getattr(loc, "type", None):
                    loc_str += f" (type: {getattr(loc, 'type')})"
                location_lines.append(loc_str)
            
            return "\n".join(location_lines)
        except Exception as e:
            return f"Error retrieving locations: {str(e)}"
    
    @tool
    def get_location_equipment(location_name: str) -> str:
        """
        Get all equipment at a specific location by name.
        
        Args:
            location_name: Name of the location
        
        Returns:
            Formatted string with equipment information (no IDs)
        """
        try:
            # Find location by name
            location = location_repo.get_by_user_and_name(user_db_id, location_name)
            if not location or location.user_id != user_db_id:
                return f"Error: Location '{location_name}' not found"
            
            equipment_list = equipment_repo.get_by_location_id(location.id)
            if not equipment_list:
                return f"No equipment found at location '{location_name}'"
            
            equipment_lines = []
            for eq in equipment_list:
                eq_str = f"• {eq.type}"
                if getattr(eq, "weight", None):
                    eq_str += f" (weight: {getattr(eq, 'weight')}kg)"
                if getattr(eq, "max_weight", None):
                    eq_str += f" (max: {getattr(eq, 'max_weight')}kg)"
                equipment_lines.append(eq_str)
            
            return "\n".join(equipment_lines)
        except Exception as e:
            return f"Error retrieving equipment: {str(e)}"
    
    @tool
    def get_all_equipment() -> str:
        """
        Get all equipment for the user, grouped by location.
        
        Returns:
            Formatted string with all equipment information (no IDs)
        """
        try:
            locations = location_repo.get_by_user_id(user_db_id)
            if not locations:
                return "No locations found"
            
            result_lines = []
            for loc in locations:
                equipment_list = equipment_repo.get_by_location_id(loc.id)
                result_lines.append(f"{loc.name}:")
                if equipment_list:
                    for eq in equipment_list:
                        eq_str = f"  • {eq.type}"
                        if getattr(eq, "weight", None):
                            eq_str += f" (weight: {getattr(eq, 'weight')}kg)"
                        if getattr(eq, "max_weight", None):
                            eq_str += f" (max: {getattr(eq, 'max_weight')}kg)"
                        result_lines.append(eq_str)
                else:
                    result_lines.append("  No equipment")
            
            return "\n".join(result_lines)
        except Exception as e:
            return f"Error retrieving equipment: {str(e)}"
    
    return [
        update_user_data,
        add_location,
        update_location,
        delete_location,
        add_equipment,
        update_equipment,
        delete_equipment,
        get_user_locations,
        get_location_equipment,
        get_all_equipment,
    ]


def create_workout_generation_tool(llm) -> List:
    """
    Create workout generation tool.
    
    Args:
        llm: LangChain LLM instance for workout generation
    
    Returns:
        List containing the workout generation tool
    """
    from src.llm.models import WorkoutPlan
    
    @tool
    async def generate_workout_plan(
        location_name: Optional[str] = None,
        location_type: Optional[str] = None,
        equipment_info: Optional[str] = None,
        workout_type: Optional[str] = None,
        user_height: Optional[float] = None,
        user_weight: Optional[float] = None,
    ) -> str:
        """Generate a workout plan. Equipment info is comma-separated equipment names."""
        try:
            prompt = f"Generate a workout plan organized into circuits."
            
            if location_name:
                prompt += f" Location: {location_name}"
                if location_type:
                    prompt += f" ({location_type})"
            
            if equipment_info:
                prompt += f"\nEquipment available: {equipment_info}"
                prompt += f"\nIMPORTANT: Only include exercises that use the listed equipment OR require no equipment (bodyweight exercises like push-ups, squats, jumping jacks, burpees, planks, lunges, etc.)."
            else:
                prompt += f"\nIMPORTANT: Only include bodyweight exercises that require no equipment (push-ups, squats, jumping jacks, burpees, planks, lunges, etc.)."
            
            if workout_type:
                prompt += f"\nWorkout type: {workout_type}"
            
            prompt += f"\n\nFormat the exercises as a list where exercises are grouped into circuits. Each circuit contains exercises that should be done sequentially, and the entire circuit is repeated for a specified number of sets. Format each exercise string as: 'Circuit 1 (3 sets): Pull-ups, Dips, Squats' or 'Circuit 2 (4 sets): Deadlifts, Bench Press'. Each exercise in a circuit should be listed with its reps/sets info. For example: 'Circuit 1 (3 sets): Pull-ups (8 reps), Dips (10 reps), Squats (15 reps)'. Include warm-up exercises as 'Warm-up: [exercise]' and cool-down exercises as 'Cool-down: [exercise]'."
            
            # Don't include user data in prompt - keep it generic
            
            structured_llm = llm.with_structured_output(WorkoutPlan)
            workout_plan = await structured_llm.ainvoke(prompt)
            
            import json
            return json.dumps({
                "exercises": workout_plan.exercises,
                "workout_time": workout_plan.workout_time,
                "description": workout_plan.description
            })
        except Exception as e:
            return f"Error: {str(e)}"
    
    return [generate_workout_plan]
