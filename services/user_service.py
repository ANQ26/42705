import logging
from typing import List, Optional, Tuple, Dict, Any
from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import or_

from models import db, User, Department
from config import Config
from services.base_service import ServiceBase, QueryOptimizer, PermissionChecker

logger = logging.getLogger(__name__)


def get_user_by_id(user_id: int) -> Optional[User]:
    try:
        if user_id is None:
            return None
        return User.query.get(user_id)
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_user_by_id error: {str(e)}")
        return None


def get_user_by_username(username: str) -> Optional[User]:
    try:
        if not username:
            return None
        return User.query.filter_by(username=username).first()
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_user_by_username error: {str(e)}")
        return None


def get_user_by_email(email: str) -> Optional[User]:
    try:
        if not email:
            return None
        return User.query.filter_by(email=email).first()
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_user_by_email error: {str(e)}")
        return None


def get_users_by_ids(user_ids: List[int]) -> Dict[int, User]:
    return QueryOptimizer.get_by_ids(User, user_ids)


def create_user(username: str, email: str, password: str, 
                first_name: Optional[str] = None, 
                last_name: Optional[str] = None, 
                role: str = Config.ROLE_EMPLOYEE, 
                department_id: Optional[int] = None) -> Optional[User]:
    try:
        if not username or not email or not password:
            logger.warning("[UserService] create_user: missing required fields")
            return None
        
        if role not in Config.ROLES:
            logger.warning(f"[UserService] create_user: invalid role {role}")
            return None
        
        existing_user = get_user_by_username(username)
        if existing_user:
            logger.warning(f"[UserService] create_user: username {username} already exists")
            return None
        
        existing_email = get_user_by_email(email)
        if existing_email:
            logger.warning(f"[UserService] create_user: email {email} already exists")
            return None
        
        with ServiceBase.transaction_scope():
            user = User(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                role=role,
                department_id=department_id
            )
            user.set_password(password)
            db.session.add(user)
        
        logger.info(f"[UserService] Created user: username={username}, role={role}")
        return get_user_by_username(username)
        
    except Exception as e:
        logger.error(f"[UserService] create_user error: {str(e)}", exc_info=True)
        return None


def update_user(user_id: int, **kwargs) -> Optional[User]:
    try:
        user = get_user_by_id(user_id)
        if not user:
            logger.warning(f"[UserService] update_user: user {user_id} not found")
            return None
        
        valid_keys = {'username', 'email', 'first_name', 'last_name', 
                      'role', 'department_id', 'is_active'}
        
        updated = False
        for key, value in kwargs.items():
            if key in valid_keys:
                if key == 'role' and value not in Config.ROLES:
                    continue
                setattr(user, key, value)
                updated = True
        
        if updated:
            db.session.commit()
            logger.info(f"[UserService] Updated user: id={user_id}")
        
        return user
        
    except SQLAlchemyError as e:
        db.session.rollback()
        logger.error(f"[UserService] update_user error: {str(e)}")
        return None


def update_password(user_id: int, new_password: str) -> bool:
    try:
        if not new_password or len(new_password) < 6:
            logger.warning("[UserService] update_password: invalid password")
            return False
        
        user = get_user_by_id(user_id)
        if not user:
            logger.warning(f"[UserService] update_password: user {user_id} not found")
            return False
        
        user.set_password(new_password)
        db.session.commit()
        
        logger.info(f"[UserService] Password updated for user: id={user_id}")
        return True
        
    except SQLAlchemyError as e:
        db.session.rollback()
        logger.error(f"[UserService] update_password error: {str(e)}")
        return False


def get_all_users(active_only: bool = True, 
                  page: int = 1, 
                  per_page: Optional[int] = None) -> Tuple[List[User], int]:
    try:
        query = User.query
        
        if active_only:
            query = query.filter_by(is_active=True)
        
        query = query.order_by(User.created_at.desc())
        
        return ServiceBase.paginate_query(query, page, per_page)
        
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_all_users error: {str(e)}")
        return [], 0


def get_users_by_department(department_id: int, 
                            active_only: bool = True,
                            page: int = 1,
                            per_page: Optional[int] = None) -> Tuple[List[User], int]:
    try:
        if department_id is None:
            return [], 0
        
        query = User.query.filter_by(department_id=department_id)
        
        if active_only:
            query = query.filter_by(is_active=True)
        
        query = query.order_by(User.created_at.desc())
        
        return ServiceBase.paginate_query(query, page, per_page)
        
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_users_by_department error: {str(e)}")
        return [], 0


def get_managers(active_only: bool = True) -> List[User]:
    try:
        query = User.query.filter(User.role.in_(Config.MANAGER_ROLES))
        
        if active_only:
            query = query.filter_by(is_active=True)
        
        return query.order_by(User.department_id).all()
        
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_managers error: {str(e)}")
        return []


def get_admins(active_only: bool = True) -> List[User]:
    try:
        query = User.query.filter_by(role=Config.ROLE_ADMIN)
        
        if active_only:
            query = query.filter_by(is_active=True)
        
        return query.all()
        
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_admins error: {str(e)}")
        return []


def get_department_by_id(department_id: int) -> Optional[Department]:
    try:
        if department_id is None:
            return None
        return Department.query.get(department_id)
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_department_by_id error: {str(e)}")
        return None


def get_departments_by_ids(department_ids: List[int]) -> Dict[int, Department]:
    return QueryOptimizer.get_by_ids(Department, department_ids)


def get_all_departments() -> List[Department]:
    try:
        return Department.query.order_by(Department.name).all()
    except SQLAlchemyError as e:
        logger.error(f"[UserService] get_all_departments error: {str(e)}")
        return []


def create_department(name: str, description: Optional[str] = None) -> Optional[Department]:
    try:
        if not name:
            logger.warning("[UserService] create_department: missing name")
            return None
        
        existing = Department.query.filter_by(name=name).first()
        if existing:
            logger.warning(f"[UserService] create_department: name {name} already exists")
            return None
        
        with ServiceBase.transaction_scope():
            department = Department(name=name, description=description)
            db.session.add(department)
        
        logger.info(f"[UserService] Created department: name={name}")
        return Department.query.filter_by(name=name).first()
        
    except Exception as e:
        logger.error(f"[UserService] create_department error: {str(e)}", exc_info=True)
        return None


def update_department(department_id: int, **kwargs) -> Optional[Department]:
    try:
        department = get_department_by_id(department_id)
        if not department:
            logger.warning(f"[UserService] update_department: department {department_id} not found")
            return None
        
        valid_keys = {'name', 'description'}
        updated = False
        
        for key, value in kwargs.items():
            if key in valid_keys:
                setattr(department, key, value)
                updated = True
        
        if updated:
            db.session.commit()
            logger.info(f"[UserService] Updated department: id={department_id}")
        
        return department
        
    except SQLAlchemyError as e:
        db.session.rollback()
        logger.error(f"[UserService] update_department error: {str(e)}")
        return None


def delete_department(department_id: int) -> bool:
    try:
        department = get_department_by_id(department_id)
        if not department:
            logger.warning(f"[UserService] delete_department: department {department_id} not found")
            return False
        
        user_count = department.users.count() if hasattr(department, 'users') else 0
        if user_count > 0:
            logger.warning(
                f"[UserService] delete_department: department {department_id} "
                f"has {user_count} users, cannot delete"
            )
            return False
        
        with ServiceBase.transaction_scope():
            db.session.delete(department)
        
        logger.info(f"[UserService] Deleted department: id={department_id}")
        return True
        
    except Exception as e:
        logger.error(f"[UserService] delete_department error: {str(e)}", exc_info=True)
        return False


def search_users(keyword: str, active_only: bool = True,
                 page: int = 1, per_page: Optional[int] = None) -> Tuple[List[User], int]:
    try:
        if not keyword:
            return get_all_users(active_only, page, per_page)
        
        query = User.query.filter(
            or_(
                User.username.ilike(f'%{keyword}%'),
                User.first_name.ilike(f'%{keyword}%'),
                User.last_name.ilike(f'%{keyword}%'),
                User.email.ilike(f'%{keyword}%')
            )
        )
        
        if active_only:
            query = query.filter_by(is_active=True)
        
        return ServiceBase.paginate_query(query, page, per_page)
        
    except SQLAlchemyError as e:
        logger.error(f"[UserService] search_users error: {str(e)}")
        return [], 0


def check_user_permission(user: Optional[User], resource_owner_id: Optional[int] = None,
                          required_roles: Optional[List[str]] = None) -> bool:
    return PermissionChecker.validate_user_permission(
        user_id=user.id if user else None,
        resource_owner_id=resource_owner_id,
        user_role=user.role if user else None,
        required_roles=required_roles
    )
