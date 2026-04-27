from models import db, InventoryCheck, CheckItem, Inventory, Item, Department, User
from datetime import datetime, date
import uuid


def generate_check_no():
    return f"CK{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:4].upper()}"


def get_check_by_id(check_id):
    return InventoryCheck.query.get(check_id)


def get_check_by_no(check_no):
    return InventoryCheck.query.filter_by(check_no=check_no).first()


def get_all_checks():
    return InventoryCheck.query.order_by(InventoryCheck.created_at.desc()).all()


def get_checks_by_department(department_id):
    return InventoryCheck.query.filter_by(department_id=department_id).order_by(
        InventoryCheck.created_at.desc()
    ).all()


def get_checks_by_checker(checker_id):
    return InventoryCheck.query.filter_by(checker_id=checker_id).order_by(
        InventoryCheck.created_at.desc()
    ).all()


def get_checks_by_status(status):
    return InventoryCheck.query.filter_by(status=status).order_by(
        InventoryCheck.created_at.desc()
    ).all()


def create_inventory_check(title, department_id, checker_id, check_type='full',
                            check_date=None, notes=None):
    check = InventoryCheck(
        check_no=generate_check_no(),
        title=title,
        department_id=department_id,
        checker_id=checker_id,
        check_type=check_type,
        check_date=check_date or date.today(),
        status='draft',
        notes=notes
    )
    db.session.add(check)
    db.session.commit()
    
    if check_type == 'full':
        populate_check_items(check.id, department_id)
    
    return check


def populate_check_items(check_id, department_id):
    check = get_check_by_id(check_id)
    if not check:
        return False
    
    inventories = Inventory.query.filter_by(department_id=department_id, status='active').all()
    
    check.total_items = len(inventories)
    check.normal_items = 0
    check.surplus_items = 0
    check.deficit_items = 0
    check.surplus_amount = 0
    check.deficit_amount = 0
    
    for inv in inventories:
        item = inv.item
        check_item = CheckItem(
            inventory_check_id=check.id,
            inventory_id=inv.id,
            item_name=item.name if item else '未知物资',
            specification=item.specification if item else '',
            unit=item.unit if item else '',
            unit_price=item.unit_price if item else 0,
            book_quantity=inv.quantity,
            actual_quantity=inv.quantity,
            difference_quantity=0,
            difference_amount=0,
            check_result='normal'
        )
        db.session.add(check_item)
    
    db.session.commit()
    return True


def update_check_item(check_item_id, actual_quantity, notes=None):
    check_item = CheckItem.query.get(check_item_id)
    if not check_item:
        return False
    
    check_item.actual_quantity = actual_quantity
    check_item.difference_quantity = actual_quantity - check_item.book_quantity
    check_item.difference_amount = check_item.difference_quantity * check_item.unit_price
    check_item.notes = notes
    
    if check_item.difference_quantity == 0:
        check_item.check_result = 'normal'
    elif check_item.difference_quantity > 0:
        check_item.check_result = 'surplus'
    else:
        check_item.check_result = 'deficit'
    
    db.session.commit()
    
    check = check_item.inventory_check
    if check:
        recalculate_check_summary(check.id)
    
    return True


def recalculate_check_summary(check_id):
    check = get_check_by_id(check_id)
    if not check:
        return False
    
    items = check.items.all()
    
    normal_count = 0
    surplus_count = 0
    deficit_count = 0
    surplus_amount = 0
    deficit_amount = 0
    
    for item in items:
        if item.check_result == 'normal':
            normal_count += 1
        elif item.check_result == 'surplus':
            surplus_count += 1
            surplus_amount += item.difference_amount
        elif item.check_result == 'deficit':
            deficit_count += 1
            deficit_amount += abs(item.difference_amount)
    
    check.normal_items = normal_count
    check.surplus_items = surplus_count
    check.deficit_items = deficit_count
    check.surplus_amount = surplus_amount
    check.deficit_amount = deficit_amount
    
    db.session.commit()
    return True


def submit_check(check_id):
    check = get_check_by_id(check_id)
    if not check or check.status != 'draft':
        return False
    
    check.status = 'submitted'
    db.session.commit()
    return True


def complete_check(check_id):
    check = get_check_by_id(check_id)
    if not check or check.status != 'submitted':
        return False
    
    check.status = 'completed'
    db.session.commit()
    return True


def get_check_report(check_id):
    check = get_check_by_id(check_id)
    if not check:
        return None
    
    items = check.items.all()
    
    normal_items = [i for i in items if i.check_result == 'normal']
    surplus_items = [i for i in items if i.check_result == 'surplus']
    deficit_items = [i for i in items if i.check_result == 'deficit']
    
    return {
        'check': check,
        'normal_items': normal_items,
        'surplus_items': surplus_items,
        'deficit_items': deficit_items,
        'summary': {
            'total': len(items),
            'normal': len(normal_items),
            'surplus': len(surplus_items),
            'deficit': len(deficit_items),
            'surplus_amount': sum(i.difference_amount for i in surplus_items),
            'deficit_amount': sum(abs(i.difference_amount) for i in deficit_items)
        }
    }


def get_check_items_by_result(check_id, check_result):
    return CheckItem.query.filter_by(
        inventory_check_id=check_id,
        check_result=check_result
    ).all()
