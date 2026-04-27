import logging
from contextlib import contextmanager
from typing import Any, Optional, List, Dict, Tuple, TypeVar, Generic

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Query

from models import db
from config import Config

logger = logging.getLogger(__name__)

T = TypeVar('T')


class ServiceBase:
    @staticmethod
    @contextmanager
    def transaction_scope():
        try:
            yield
            db.session.commit()
            logger.debug("[Transaction] Committed successfully")
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[Transaction] Rollback due to database error: {str(e)}", exc_info=True)
            raise
        except Exception as e:
            db.session.rollback()
            logger.error(f"[Transaction] Rollback due to unexpected error: {str(e)}", exc_info=True)
            raise
    
    @staticmethod
    def safe_get(obj: Any, attr: str, default: Any = None) -> Any:
        try:
            if obj is None:
                return default
            value = getattr(obj, attr, default)
            return value if value is not None else default
        except Exception:
            return default
    
    @staticmethod
    def safe_get_related(obj: Any, relation_attr: str, attr: str, default: Any = None) -> Any:
        try:
            if obj is None:
                return default
            related = getattr(obj, relation_attr, None)
            if related is None:
                return default
            value = getattr(related, attr, default)
            return value if value is not None else default
        except Exception:
            return default
    
    @staticmethod
    def paginate_query(query: Query, page: int = 1, 
                       per_page: int = None) -> Tuple[List[Any], int]:
        if per_page is None:
            per_page = Config.DEFAULT_PAGE_SIZE
        
        per_page = min(per_page, Config.MAX_PAGE_SIZE)
        page = max(page, 1)
        
        try:
            total = query.count()
            
            items = query.paginate(
                page=page,
                per_page=per_page,
                error_out=False
            ).items
            
            return items, total
        except SQLAlchemyError as e:
            logger.error(f"[Paginate] Error: {str(e)}")
            return [], 0
    
    @staticmethod
    def batch_commit_batch(objects: List[Any], batch_size: int = None) -> int:
        if not objects:
            return 0
        
        if batch_size is None:
            batch_size = Config.DB_COMMIT_BATCH_SIZE
        
        count = 0
        try:
            with ServiceBase.transaction_scope():
                for idx, obj in enumerate(objects):
                    db.session.add(obj)
                    count += 1
                    
                    if (idx + 1) % batch_size == 0:
                        db.session.commit()
                        logger.debug(f"[BatchCommit] Flushed {idx + 1} objects")
                
                db.session.commit()
            
            logger.info(f"[BatchCommit] Successfully committed {count} objects")
            return count
            
        except Exception as e:
            logger.error(f"[BatchCommit] Failed: {str(e)}", exc_info=True)
            raise
    
    @staticmethod
    def bulk_update(model_class, ids: List[int], updates: Dict[str, Any]) -> int:
        if not ids:
            return 0
        
        try:
            count = model_class.query.filter(
                model_class.id.in_(ids)
            ).update(updates, synchronize_session='fetch')
            
            db.session.commit()
            logger.info(f"[BulkUpdate] Updated {count} records")
            return count
            
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[BulkUpdate] Failed: {str(e)}")
            raise
    
    @staticmethod
    def validate_user_permission(user_id: int, resource_owner_id: Optional[int] = None,
                           user_role: Optional[str] = None,
                           required_roles: Optional[List[str]] = None) -> bool:
        if required_roles and user_role:
            if user_role not in required_roles:
                logger.warning(
                    f"[Permission] Access denied: user_role={user_role}, "
                    f"required_roles={required_roles}"
                )
                return False
        
        if resource_owner_id and user_id != resource_owner_id:
            if user_role not in Config.MANAGER_ROLES:
                logger.warning(
                    f"[Permission] Access denied: user_id={user_id} "
                    f"is not owner (owner_id={resource_owner_id}"
                )
                return False
        
        return True


class QueryOptimizer:
    @staticmethod
    def get_by_ids(model_class, ids: List[int]) -> Dict[int, Any]:
        if not ids:
            return {}
        
        try:
            items = model_class.query.filter(model_class.id.in_(ids)).all()
            return {item.id: item for item in items}
        except SQLAlchemyError as e:
            logger.error(f"[QueryOptimizer] get_by_ids error: {str(e)}")
            return {}
    
    @staticmethod
    def get_by_field(model_class, field_name: str, values: List[Any]) -> Dict[Any, List[Any]]:
        if not values:
            return {}
        
        try:
            field = getattr(model_class, field_name)
            items = model_class.query.filter(field.in_(values)).all()
            
            result = {}
            for item in items:
                key = getattr(item, field_name)
                if key not in result:
                    result[key] = []
                result[key].append(item)
            
            return result
        except SQLAlchemyError as e:
            logger.error(f"[QueryOptimizer] get_by_field error: {str(e)}")
            return {}
    
    @staticmethod
    def preload_relationships(items: List[Any], relationship_attrs: List[str]) -> None:
        if not items:
            return
        
        try:
            first_item = items[0]
            for attr in relationship_attrs:
                try:
                    ids = list({
                        ServiceBase.safe_get(item, f'{attr}_id') for item in items}
                    })
                    
                    if not ids or None in ids:
                        ids = [i for i in ids if i is not None]
                    
                    if ids:
                        related_model = getattr(type(first_item), attr).property.mapper.class_
                        related_map = QueryOptimizer.get_by_ids(related_model, ids)
                        
                        for item in items:
                            related_id = ServiceBase.safe_get(item, f'{attr}_id')
                            if related_id and related_id in related_map:
                                setattr(item, attr, related_map[related_id])
                                
                except Exception as e:
                    logger.warning(f"[QueryOptimizer] Failed to preload {attr}: {str(e)}")
                    
        except Exception as e:
            logger.error(f"[QueryOptimizer] preload_relationships error: {str(e)}")


class PermissionChecker:
    @staticmethod
    def can_view(user, resource_owner_id=None):
        return ServiceBase.validate_user_permission(
            user_id=user.id if user else None,
            resource_owner_id=resource_owner_id,
            user_role=user.role if user else None
        )
    
    @staticmethod
    def can_edit(user, resource_owner_id=None):
        if not user:
            return False
        
        if user.is_admin():
            return True
        
        if resource_owner_id and user.id == resource_owner_id:
            return True
        
        return False
    
    @staticmethod
    def is_manager(user):
        if not user:
            return False
        return user.is_manager()
    
    @staticmethod
    def is_admin(user):
        if not user:
            return False
        return user.is_admin()
    
    @staticmethod
    def is_department_member(user, department_id):
        if not user:
            return False
        
        if user.is_admin():
            return True
        
        return user.department_id == department_id
