from models import db, Category, Item, Inventory, OperationLog, User
from datetime import datetime, date
from config import Config


def get_category_by_id(category_id):
    return Category.query.get(category_id)


def get_category_by_code(code):
    return Category.query.filter_by(code=code).first()


def get_all_categories():
    return Category.query.all()


def get_root_categories():
    return Category.query.filter_by(parent_id=None).all()


def get_category_children(parent_id):
    return Category.query.filter_by(parent_id=parent_id).all()


def create_category(name, code, parent_id=None, description=None, 
                    is_high_consumption=False, replacement_cycle_days=None):
    if Category.query.filter_by(code=code).first():
        return None
    category = Category(
        name=name,
        code=code,
        parent_id=parent_id if parent_id > 0 else None,
        description=description,
        is_high_consumption=is_high_consumption,
        replacement_cycle_days=replacement_cycle_days
    )
    db.session.add(category)
    db.session.commit()
    return category


def update_category(category_id, **kwargs):
    category = get_category_by_id(category_id)
    if not category:
        return None
    if 'parent_id' in kwargs and kwargs['parent_id'] == 0:
        kwargs['parent_id'] = None
    for key, value in kwargs.items():
        if hasattr(category, key) and key != 'id':
            setattr(category, key, value)
    db.session.commit()
    return category


def get_item_by_id(item_id):
    return Item.query.get(item_id)


def get_item_by_code(code):
    return Item.query.filter_by(code=code).first()


def get_all_items():
    return Item.query.all()


def get_active_items():
    return Item.query.filter_by(status='active').all()


def get_items_by_category(category_id):
    return Item.query.filter_by(category_id=category_id).all()


def get_low_stock_items(threshold=None):
    threshold = threshold or Config.STOCK_ALERT_THRESHOLD
    from sqlalchemy.sql import func
    low_stock = db.session.query(
        Item,
        func.sum(Inventory.quantity).label('total_quantity')
    ).outerjoin(Inventory).group_by(Item.id).having(
        func.sum(Inventory.quantity) < threshold
    ).all()
    return low_stock


def create_item(name, code, category_id=None, specification=None, unit=None,
                unit_price=0, description=None, min_stock=5, max_stock=None, status='active'):
    if Item.query.filter_by(code=code).first():
        return None
    item = Item(
        name=name,
        code=code,
        category_id=category_id if category_id > 0 else None,
        specification=specification,
        unit=unit,
        unit_price=unit_price,
        description=description,
        min_stock=min_stock,
        max_stock=max_stock,
        status=status
    )
    db.session.add(item)
    db.session.commit()
    return item


def update_item(item_id, **kwargs):
    item = get_item_by_id(item_id)
    if not item:
        return None
    if 'category_id' in kwargs and kwargs['category_id'] == 0:
        kwargs['category_id'] = None
    for key, value in kwargs.items():
        if hasattr(item, key) and key != 'id':
            setattr(item, key, value)
    db.session.commit()
    return item


def get_inventory_by_id(inventory_id):
    return Inventory.query.get(inventory_id)


def get_all_inventories():
    return Inventory.query.all()


def get_inventories_by_item(item_id):
    return Inventory.query.filter_by(item_id=item_id).all()


def get_inventories_by_department(department_id):
    return Inventory.query.filter_by(department_id=department_id).all()


def get_inventory_quantity(item_id, department_id=None):
    from sqlalchemy.sql import func
    query = db.session.query(func.sum(Inventory.quantity).label('total')).filter_by(item_id=item_id)
    if department_id:
        query = query.filter_by(department_id=department_id)
    result = query.first()
    return result.total or 0 if result else 0


def create_inventory(item_id, quantity, department_id=None, location=None,
                      batch_number=None, purchase_date=None, expiry_date=None):
    item = get_item_by_id(item_id)
    if not item:
        return None
    inventory = Inventory(
        item_id=item_id,
        department_id=department_id,
        quantity=quantity,
        location=location,
        batch_number=batch_number,
        purchase_date=purchase_date,
        expiry_date=expiry_date,
        status='active'
    )
    db.session.add(inventory)
    db.session.commit()
    return inventory


def update_inventory_quantity(inventory_id, quantity_change, operation_type, operator_id,
                                reference_type=None, reference_id=None, notes=None):
    inventory = get_inventory_by_id(inventory_id)
    if not inventory:
        return False
    
    new_quantity = inventory.quantity + quantity_change
    if new_quantity < 0:
        return False
    
    inventory.quantity = new_quantity
    
    operator = User.query.get(operator_id)
    operator_name = operator.get_full_name() if operator else None
    
    log = OperationLog(
        inventory_id=inventory_id,
        operation_type=operation_type,
        quantity=abs(quantity_change),
        balance_quantity=new_quantity,
        reference_type=reference_type,
        reference_id=reference_id,
        operator_id=operator_id,
        operator_name=operator_name,
        notes=notes,
        created_at=datetime.utcnow()
    )
    db.session.add(log)
    db.session.commit()
    return True


def get_operation_logs(inventory_id=None, limit=100):
    query = OperationLog.query
    if inventory_id:
        query = query.filter_by(inventory_id=inventory_id)
    return query.order_by(OperationLog.created_at.desc()).limit(limit).all()


def get_operation_logs_by_type(operation_type, limit=100):
    return OperationLog.query.filter_by(operation_type=operation_type).order_by(
        OperationLog.created_at.desc()
    ).limit(limit).all()
