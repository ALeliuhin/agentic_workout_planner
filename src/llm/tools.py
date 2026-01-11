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
            Success message with location ID or error
        """
        try:
            location, created = location_repo.get_or_create(user_db_id, name, location_type)
            if created:
                return f"Successfully added location '{name}' (ID: {location.id})"
            else:
                return f"Location '{name}' already exists (ID: {location.id})"
        except Exception as e:
            return f"Error adding location: {str(e)}"
    
    @tool
    def update_location(location_id: int, name: Optional[str] = None, location_type: Optional[str] = None) -> str:
        """
        Update an existing location.
        
        Args:
            location_id: ID of the location to update
            name: New name (optional)
            location_type: New type (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Verify location belongs to user
            location = location_repo.get_by_id(location_id)
            if not location or location.user_id != user_db_id:
                return f"Error: Location with ID {location_id} not found or doesn't belong to user"
            
            result = location_repo.update(location_id, name=name, location_type=location_type)
            if result:
                return f"Successfully updated location (ID: {location_id})"
            return "No updates were made"
        except Exception as e:
            return f"Error updating location: {str(e)}"
    
    @tool
    def delete_location(location_id: int) -> str:
        """
        Delete a location and all its equipment.
        
        Args:
            location_id: ID of the location to delete
        
        Returns:
            Success message or error
        """
        try:
            # Verify location belongs to user
            location = location_repo.get_by_id(location_id)
            if not location or location.user_id != user_db_id:
                return f"Error: Location with ID {location_id} not found or doesn't belong to user"
            
            success = location_repo.delete(location_id)
            if success:
                return f"Successfully deleted location (ID: {location_id})"
            return f"Error: Could not delete location (ID: {location_id})"
        except Exception as e:
            return f"Error deleting location: {str(e)}"
    
    @tool
    def add_equipment(location_id: int, equipment_type: str, 
                     weight: Optional[float] = None, max_weight: Optional[float] = None) -> str:
        """
        Add equipment to a location.
        
        Args:
            location_id: ID of the location
            equipment_type: Type of equipment (e.g., 'pull-up bar', 'dumbbells')
            weight: Weight of equipment in kg (optional)
            max_weight: Maximum weight for equipment in kg (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Verify location belongs to user
            location = location_repo.get_by_id(location_id)
            if not location or location.user_id != user_db_id:
                return f"Error: Location with ID {location_id} not found or doesn't belong to user"
            
            equipment, created = equipment_repo.get_or_create(
                user_db_id, location_id, equipment_type, weight=weight, max_weight=max_weight
            )
            if created:
                return f"Successfully added equipment '{equipment_type}' to location (ID: {equipment.id})"
            else:
                return f"Equipment '{equipment_type}' already exists at this location (ID: {equipment.id})"
        except Exception as e:
            return f"Error adding equipment: {str(e)}"
    
    @tool
    def update_equipment(equipment_id: int, weight: Optional[float] = None, 
                        max_weight: Optional[float] = None) -> str:
        """
        Update equipment properties.
        
        Args:
            equipment_id: ID of the equipment to update
            weight: New weight in kg (optional)
            max_weight: New max weight in kg (optional)
        
        Returns:
            Success message or error
        """
        try:
            # Verify equipment belongs to user
            equipment = equipment_repo.get_by_id(equipment_id)
            if not equipment or equipment.user_id != user_db_id:
                return f"Error: Equipment with ID {equipment_id} not found or doesn't belong to user"
            
            result = equipment_repo.update(equipment_id, weight=weight, max_weight=max_weight)
            if result:
                return f"Successfully updated equipment (ID: {equipment_id})"
            return "No updates were made"
        except Exception as e:
            return f"Error updating equipment: {str(e)}"
    
    @tool
    def delete_equipment(equipment_id: int) -> str:
        """
        Delete equipment.
        
        Args:
            equipment_id: ID of the equipment to delete
        
        Returns:
            Success message or error
        """
        try:
            # Verify equipment belongs to user
            equipment = equipment_repo.get_by_id(equipment_id)
            if not equipment or equipment.user_id != user_db_id:
                return f"Error: Equipment with ID {equipment_id} not found or doesn't belong to user"
            
            success = equipment_repo.delete(equipment_id)
            if success:
                return f"Successfully deleted equipment (ID: {equipment_id})"
            return f"Error: Could not delete equipment (ID: {equipment_id})"
        except Exception as e:
            return f"Error deleting equipment: {str(e)}"
    
    @tool
    def get_user_locations() -> str:
        """
        Get all locations associated with the user.
        
        Returns:
            JSON string with locations information
        """
        try:
            locations = location_repo.get_by_user_id(user_db_id)
            if not locations:
                return "No locations found for user"
            
            locations_data = []
            for loc in locations:
                locations_data.append({
                    "id": loc.id,
                    "name": loc.name,
                    "type": getattr(loc, "type", None)
                })
            
            import json
            return json.dumps(locations_data, indent=2)
        except Exception as e:
            return f"Error retrieving locations: {str(e)}"
    
    @tool
    def get_location_equipment(location_id: int) -> str:
        """
        Get all equipment at a specific location.
        
        Args:
            location_id: ID of the location
        
        Returns:
            JSON string with equipment information
        """
        try:
            # Verify location belongs to user
            location = location_repo.get_by_id(location_id)
            if not location or location.user_id != user_db_id:
                return f"Error: Location with ID {location_id} not found or doesn't belong to user"
            
            equipment_list = equipment_repo.get_by_location_id(location_id)
            if not equipment_list:
                return f"No equipment found at location (ID: {location_id})"
            
            equipment_data = []
            for eq in equipment_list:
                equipment_data.append({
                    "id": eq.id,
                    "type": eq.type,
                    "weight": getattr(eq, "weight", None),
                    "max_weight": getattr(eq, "max_weight", None)
                })
            
            import json
            return json.dumps(equipment_data, indent=2)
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
    def generate_workout_plan(
        location_name: Optional[str] = None,
        location_type: Optional[str] = None,
        equipment_info: Optional[str] = None,
        workout_type: Optional[str] = None,
        user_height: Optional[float] = None,
        user_weight: Optional[float] = None,
    ) -> str:
        """
        Generate a workout plan based on location, equipment, and user data.
        
        Args:
            location_name: Name of the location
            location_type: Type of location (e.g., 'gym', 'street')
            equipment_info: JSON string with equipment information
            workout_type: Type of workout (e.g., 'strength', 'cardio', 'jogging')
            user_height: User height in cm
            user_weight: User weight in kg
        
        Returns:
            JSON string with workout plan (exercises, workout_time, description)
        """
        try:
            # Build prompt for workout generation
            prompt_parts = ["Generate a workout plan with the following information:"]
            
            if user_height and user_weight:
                prompt_parts.append(f"User: {user_weight} kg, {user_height} cm tall")
            
            if location_name:
                location_desc = f"Location: {location_name}"
                if location_type:
                    location_desc += f" ({location_type})"
                prompt_parts.append(location_desc)
            
            if equipment_info:
                prompt_parts.append(f"Available equipment: {equipment_info}")
            
            if workout_type:
                prompt_parts.append(f"Workout type: {workout_type}")
            
            prompt_parts.append("\nGenerate a structured workout plan with exercises, estimated time, and description.")
            prompt = "\n".join(prompt_parts)
            
            # Use structured output
            structured_llm = llm.with_structured_output(WorkoutPlan)
            workout_plan = structured_llm.invoke(prompt)
            
            import json
            return json.dumps({
                "exercises": workout_plan.exercises,
                "workout_time": workout_plan.workout_time,
                "description": workout_plan.description
            }, indent=2)
        except Exception as e:
            return f"Error generating workout plan: {str(e)}"
    
    return [generate_workout_plan]
