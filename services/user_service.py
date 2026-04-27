from models import db, User, Department
from datetime import datetime


def get_user_by_id(user_id):
    return User.query.get(user_id)


def get_user_by_username(username):
    return User.query.filter_by(username=username).first()


def get_user_by_email(email):
    return User.query.filter_by(email=email).first()


def create_user(username, email, password, first_name=None, last_name=None, 
                role='employee', department_id=None):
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
    db.session.commit()
    return user


def update_user(user_id, **kwargs):
    user = get_user_by_id(user_id)
    if not user:
        return None
    for key, value in kwargs.items():
        if hasattr(user, key) and key != 'id' and key != 'password_hash':
            setattr(user, key, value)
    db.session.commit()
    return user


def update_password(user_id, new_password):
    user = get_user_by_id(user_id)
    if user:
        user.set_password(new_password)
        db.session.commit()
        return True
    return False


def get_all_users(active_only=True):
    query = User.query
    if active_only:
        query = query.filter_by(is_active=True)
    return query.all()


def get_users_by_department(department_id, active_only=True):
    query = User.query.filter_by(department_id=department_id)
    if active_only:
        query = query.filter_by(is_active=True)
    return query.all()


def get_managers(active_only=True):
    query = User.query.filter(User.role.in_(['admin', 'manager']))
    if active_only:
        query = query.filter_by(is_active=True)
    return query.all()


def get_department_by_id(department_id):
    return Department.query.get(department_id)


def get_all_departments():
    return Department.query.all()


def create_department(name, description=None):
    if Department.query.filter_by(name=name).first():
        return None
    department = Department(name=name, description=description)
    db.session.add(department)
    db.session.commit()
    return department


def update_department(department_id, **kwargs):
    department = get_department_by_id(department_id)
    if not department:
        return None
    for key, value in kwargs.items():
        if hasattr(department, key) and key != 'id':
            setattr(department, key, value)
    db.session.commit()
    return department


def delete_department(department_id):
    department = get_department_by_id(department_id)
    if department:
        if department.users.count() > 0:
            return False
        db.session.delete(department)
        db.session.commit()
        return True
    return False
