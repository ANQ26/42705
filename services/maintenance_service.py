from models import db, MaintenancePlan, MaintenanceRecord, Item, Inventory, User, Category
from datetime import datetime, date, timedelta
from config import Config


def get_maintenance_plan_by_id(plan_id):
    return MaintenancePlan.query.get(plan_id)


def get_all_maintenance_plans():
    return MaintenancePlan.query.order_by(MaintenancePlan.created_at.desc()).all()


def get_active_maintenance_plans():
    return MaintenancePlan.query.filter_by(status='active').order_by(
        MaintenancePlan.next_maintenance_date.asc()
    ).all()


def get_maintenance_plans_by_item(item_id):
    return MaintenancePlan.query.filter_by(item_id=item_id).order_by(
        MaintenancePlan.created_at.desc()
    ).all()


def get_maintenance_plans_by_responsible(user_id):
    return MaintenancePlan.query.filter_by(responsible_user_id=user_id).order_by(
        MaintenancePlan.next_maintenance_date.asc()
    ).all()


def get_due_soon_maintenance_plans(days=7):
    today = date.today()
    target_date = today + timedelta(days=days)
    return MaintenancePlan.query.filter(
        MaintenancePlan.status == 'active',
        MaintenancePlan.next_maintenance_date >= today,
        MaintenancePlan.next_maintenance_date <= target_date
    ).order_by(MaintenancePlan.next_maintenance_date.asc()).all()


def get_overdue_maintenance_plans():
    today = date.today()
    return MaintenancePlan.query.filter(
        MaintenancePlan.status == 'active',
        MaintenancePlan.next_maintenance_date < today
    ).order_by(MaintenancePlan.next_maintenance_date.asc()).all()


def create_maintenance_plan(item_id, plan_type, title, cycle_days, start_date=None,
                             inventory_id=None, description=None, responsible_user_id=None,
                             priority='normal'):
    start_date = start_date or date.today()
    next_date = start_date + timedelta(days=cycle_days)
    
    plan = MaintenancePlan(
        item_id=item_id,
        inventory_id=inventory_id,
        plan_type=plan_type,
        title=title,
        description=description,
        cycle_days=cycle_days,
        start_date=start_date,
        next_maintenance_date=next_date,
        responsible_user_id=responsible_user_id,
        status='active',
        priority=priority
    )
    db.session.add(plan)
    db.session.commit()
    return plan


def update_maintenance_plan(plan_id, **kwargs):
    plan = get_maintenance_plan_by_id(plan_id)
    if not plan:
        return None
    
    for key, value in kwargs.items():
        if hasattr(plan, key) and key != 'id':
            setattr(plan, key, value)
    
    db.session.commit()
    return plan


def deactivate_maintenance_plan(plan_id):
    plan = get_maintenance_plan_by_id(plan_id)
    if plan:
        plan.status = 'inactive'
        db.session.commit()
        return True
    return False


def get_maintenance_record_by_id(record_id):
    return MaintenanceRecord.query.get(record_id)


def get_maintenance_records_by_plan(plan_id):
    return MaintenanceRecord.query.filter_by(maintenance_plan_id=plan_id).order_by(
        MaintenanceRecord.maintenance_date.desc()
    ).all()


def get_maintenance_records_by_inventory(inventory_id):
    return MaintenanceRecord.query.filter_by(inventory_id=inventory_id).order_by(
        MaintenanceRecord.maintenance_date.desc()
    ).all()


def get_all_maintenance_records(limit=100):
    return MaintenanceRecord.query.order_by(
        MaintenanceRecord.maintenance_date.desc()
    ).limit(limit).all()


def create_maintenance_record(plan_id, inventory_id, record_type, title,
                              maintenance_date=None, cost=0, vendor=None,
                              technician=None, condition_before=None,
                              condition_after=None, result=None, description=None,
                              notes=None, operator_id=None):
    maintenance_date = maintenance_date or date.today()
    
    record = MaintenanceRecord(
        maintenance_plan_id=plan_id,
        inventory_id=inventory_id,
        record_type=record_type,
        title=title,
        description=description,
        maintenance_date=maintenance_date,
        cost=cost,
        vendor=vendor,
        technician=technician,
        condition_before=condition_before,
        condition_after=condition_after,
        result=result,
        operator_id=operator_id,
        notes=notes
    )
    db.session.add(record)
    
    if plan_id:
        plan = get_maintenance_plan_by_id(plan_id)
        if plan:
            next_date = maintenance_date + timedelta(days=plan.cycle_days)
            plan.next_maintenance_date = next_date
            record.next_maintenance_date = next_date
    
    db.session.commit()
    return record


def create_auto_maintenance_plans_for_high_consumption():
    high_consumption_categories = Category.query.filter_by(is_high_consumption=True).all()
    
    created_plans = []
    for category in high_consumption_categories:
        items = Item.query.filter_by(category_id=category.id, status='active').all()
        for item in items:
            existing_plan = MaintenancePlan.query.filter_by(
                item_id=item.id,
                status='active'
            ).first()
            
            if not existing_plan:
                cycle_days = category.replacement_cycle_days or 90
                plan = create_maintenance_plan(
                    item_id=item.id,
                    plan_type='replacement',
                    title=f"{item.name} - 定期更换维护",
                    cycle_days=cycle_days,
                    description=f"高损耗用品自动维护计划: {category.name}",
                    priority='normal'
                )
                created_plans.append(plan)
    
    return created_plans


def get_maintenance_dashboard_data():
    today = date.today()
    
    active_plans = get_active_maintenance_plans()
    due_soon = get_due_soon_maintenance_plans(7)
    overdue = get_overdue_maintenance_plans()
    
    recent_records = get_all_maintenance_records(20)
    
    total_cost_this_month = db.session.query(
        db.func.sum(MaintenanceRecord.cost)
    ).filter(
        db.func.strftime('%Y-%m', MaintenanceRecord.maintenance_date) == today.strftime('%Y-%m')
    ).scalar() or 0
    
    return {
        'active_plans_count': len(active_plans),
        'due_soon_count': len(due_soon),
        'overdue_count': len(overdue),
        'due_soon_plans': due_soon[:10],
        'overdue_plans': overdue,
        'recent_records': recent_records,
        'total_cost_this_month': total_cost_this_month
    }
