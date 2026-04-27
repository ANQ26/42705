from models import db, Request, RequestItem, Approval, Purchase, PurchaseItem, Usage, UsageItem, Scrap, ScrapItem
from models import Item, Inventory, OperationLog, User, Department
from datetime import datetime, date
from config import Config


def get_request_by_id(request_id):
    return Request.query.get(request_id)


def get_all_requests():
    return Request.query.order_by(Request.created_at.desc()).all()


def get_requests_by_user(user_id):
    return Request.query.filter_by(creator_id=user_id).order_by(Request.created_at.desc()).all()


def get_requests_by_status(status):
    return Request.query.filter_by(status=status).order_by(Request.created_at.desc()).all()


def get_requests_by_type(request_type):
    return Request.query.filter_by(request_type=request_type).order_by(Request.created_at.desc()).all()


def get_pending_approvals(user_id, user_role):
    query = Approval.query.filter_by(status='pending')
    if user_role != 'admin':
        query = query.join(Request).filter(
            Request.department_id == User.query.get(user_id).department_id
        )
    return query.order_by(Approval.created_at.desc()).all()


def create_request(request_type, title, creator_id, department_id, description=None,
                   priority='normal', expected_date=None):
    request = Request(
        request_type=request_type,
        title=title,
        description=description,
        creator_id=creator_id,
        department_id=department_id,
        priority=priority,
        expected_date=expected_date,
        status='pending'
    )
    db.session.add(request)
    db.session.commit()
    return request


def add_request_item(request_id, item_id, item_name, specification, unit, quantity,
                       unit_price=0, reason=None):
    request = get_request_by_id(request_id)
    if not request:
        return None
    
    total_price = quantity * unit_price
    item = RequestItem(
        request_id=request_id,
        item_id=item_id if item_id > 0 else None,
        item_name=item_name,
        specification=specification,
        unit=unit,
        quantity=quantity,
        unit_price=unit_price,
        total_price=total_price,
        reason=reason
    )
    db.session.add(item)
    
    request.total_amount += total_price
    db.session.commit()
    return item


def get_request_items(request_id):
    return RequestItem.query.filter_by(request_id=request_id).all()


def create_approvals_for_request(request_id, approvers, approval_levels):
    request = get_request_by_id(request_id)
    if not request:
        return False
    
    for i, approver_id in enumerate(approvers):
        approval = Approval(
            request_id=request_id,
            approver_id=approver_id,
            approval_level=i + 1,
            status='pending'
        )
        db.session.add(approval)
    
    db.session.commit()
    return True


def process_approval(approval_id, approver_id, status, comment=None):
    approval = Approval.query.get(approval_id)
    if not approval or approval.approver_id != approver_id:
        return False
    
    approval.status = status
    approval.comment = comment
    approval.approval_time = datetime.utcnow()
    
    request = approval.request
    if status = request.status
    
    if status == 'rejected':
        request.status = 'rejected'
    else:
        all_approved = all(
            a.status == 'approved' for a in request.approvals
        )
        if all_approved:
            request.status = 'approved'
            execute_approved_request(request)
    
    db.session.commit()
    return True


def execute_approved_request(request):
    if request.request_type == 'purchase':
        create_purchase_from_request(request)
    elif request.request_type == 'usage':
        create_usage_from_request(request)
    elif request.request_type == 'scrap':
        create_scrap_from_request(request)


def create_purchase_from_request(request):
    purchase = Purchase(
        request_id=request.id,
        total_amount=request.total_amount,
        status='pending'
    )
    db.session.add(purchase)
    
    for item in request.items:
        purchase_item = PurchaseItem(
            purchase_id=purchase.id,
            item_id=item.item_id,
            quantity=item.quantity,
            unit_price=item.unit_price,
            total_price=item.total_price,
            received_quantity=0
        )
        db.session.add(purchase_item)
    
    db.session.commit()
    return purchase


def process_purchase_receipt(purchase_id, purchase_items_data):
    purchase = Purchase.query.get(purchase_id)
    if not purchase:
        return False
    
    total_received = True
    for item_data in purchase_items_data:
        purchase_item = PurchaseItem.query.get(item_data['item_id'])
        if purchase_item:
            purchase_item.received_quantity += item_data['quantity']
            
            item = purchase_item.item
            if item:
                from services.inventory_service import create_inventory, update_inventory_quantity
                inventory = create_inventory(
                    item_id=item.id,
                    quantity=item_data['quantity'],
                    department_id=purchase.request.department_id,
                    purchase_date=datetime.utcnow().date()
                )
    
    all_received = all(
        pi.quantity == pi.received_quantity for pi in purchase.items
    )
    if all_received:
        purchase.status = 'completed'
    
    purchase.delivery_date = datetime.utcnow().date()
    db.session.commit()
    return True


def create_usage_from_request(request):
    usage = Usage(
        request_id=request.id,
        user_id=request.creator_id,
        usage_date=datetime.utcnow().date(),
        status='in_use'
    )
    db.session.add(usage)
    
    for item in request.items:
        from services.inventory_service import get_inventories_by_item, get_inventory_by_id
        inventories = get_inventories_by_item(item.item_id)
        
        remaining = item.quantity
        for inv in inventories:
            if remaining <= 0:
                break
            qty = min(remaining, inv.quantity)
            
            usage_item = UsageItem(
                usage_id=usage.id,
                inventory_id=inv.id,
                quantity=qty,
                returned_quantity=0
            )
            db.session.add(usage_item)
            
            from services.inventory_service import update_inventory_quantity
            update_inventory_quantity(
                inventory_id=inv.id,
                quantity_change=-qty,
                operation_type=Config.OPERATION_OUT,
                operator_id=request.creator_id,
                reference_type='usage',
                reference_id=usage.id
            )
            remaining -= qty
    
    db.session.commit()
    return usage


def process_usage_return(usage_id, return_items_data):
    usage = Usage.query.get(usage_id)
    if not usage:
        return False
    
    for item_data in return_items_data:
        usage_item = UsageItem.query.get(item_data['item_id'])
        if usage_item:
            return_qty = item_data['quantity']
            usage_item.returned_quantity += return_qty
            
            from services.inventory_service import update_inventory_quantity
            update_inventory_quantity(
                inventory_id=usage_item.inventory_id,
                quantity_change=return_qty,
                operation_type=Config.OPERATION_RETURN,
                operator_id=usage.user_id,
                reference_type='usage',
                reference_id=usage.id,
                notes=item_data.get('notes')
            )
    
    all_returned = all(
        ui.quantity == ui.returned_quantity for ui in usage.items
    )
    if all_returned:
        usage.status = 'returned'
        usage.actual_return_date = datetime.utcnow().date()
    
    db.session.commit()
    return True


def create_scrap_from_request(request):
    scrap = Scrap(
        request_id=request.id,
        scrap_date=datetime.utcnow().date()
    )
    db.session.add(scrap)
    
    for item in request.items:
        scrap_item = ScrapItem(
            scrap_id=scrap.id,
            inventory_id=item.item_id,
            quantity=item.quantity
        )
        db.session.add(scrap_item)
        
        from services.inventory_service import get_inventory_by_id, update_inventory_quantity
        inventory = get_inventory_by_id(item.item_id)
        if inventory:
            update_inventory_quantity(
                inventory_id=inventory.id,
                quantity_change=-item.quantity,
                operation_type=Config.OPERATION_SCRAP,
                operator_id=request.creator_id,
                reference_type='scrap',
                reference_id=scrap.id
            )
            inventory.status = 'scrapped'
    
    db.session.commit()
    return scrap


def get_overdue_usages():
    today = date.today()
    return Usage.query.filter(
        Usage.status == 'in_use',
        Usage.expected_return_date < today
    ).all()
