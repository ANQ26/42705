from models import db, Notification, User, Usage, MaintenancePlan, Inventory, Request
from datetime import datetime, date, timedelta
from config import Config
from services.inventory_service import get_low_stock_items
from services.request_service import get_overdue_usages, get_pending_approvals
from services.maintenance_service import get_due_soon_maintenance_plans, get_overdue_maintenance_plans


def get_notification_by_id(notification_id):
    return Notification.query.get(notification_id)


def get_notifications_by_user(user_id, unread_only=False):
    query = Notification.query.filter_by(user_id=user_id)
    if unread_only:
        query = query.filter_by(is_read=False)
    return query.order_by(Notification.created_at.desc()).all()


def get_unread_count(user_id):
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def create_notification(user_id, notification_type, title, message,
                        reference_type=None, reference_id=None, priority='normal'):
    notification = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        reference_type=reference_type,
        reference_id=reference_id,
        priority=priority,
        is_read=False
    )
    db.session.add(notification)
    db.session.commit()
    return notification


def mark_as_read(notification_id):
    notification = get_notification_by_id(notification_id)
    if notification:
        notification.mark_as_read()
        db.session.commit()
        return True
    return False


def mark_all_as_read(user_id):
    notifications = get_notifications_by_user(user_id, unread_only=True)
    for notification in notifications:
        notification.mark_as_read()
    db.session.commit()
    return True


def delete_notification(notification_id):
    notification = get_notification_by_id(notification_id)
    if notification:
        db.session.delete(notification)
        db.session.commit()
        return True
    return False


def notify_low_stock():
    low_stock_items = get_low_stock_items()
    
    for item, current_quantity in low_stock_items:
        min_stock = item.min_stock or Config.STOCK_ALERT_THRESHOLD
        
        managers = User.query.filter(
            User.role.in_(['admin', 'manager']),
            User.is_active == True
        ).all()
        
        for manager in managers:
            existing = Notification.query.filter(
                Notification.user_id == manager.id,
                Notification.reference_type == 'item',
                Notification.reference_id == item.id,
                Notification.notification_type == 'low_stock',
                Notification.is_read == False
            ).first()
            
            if not existing:
                create_notification(
                    user_id=manager.id,
                    notification_type='low_stock',
                    title=f"库存预警: {item.name} 库存不足",
                    message=f"物资 {item.name} 当前库存为 {current_quantity}，低于最低库存 {min_stock}，请及时补充。",
                    reference_type='item',
                    reference_id=item.id,
                    priority='high'
                )
    
    return len(low_stock_items)


def notify_overdue_usages():
    overdue_usages = get_overdue_usages()
    
    for usage in overdue_usages:
        overdue_days = usage.get_overdue_days()
        
        existing = Notification.query.filter(
            Notification.user_id == usage.user_id,
            Notification.reference_type == 'usage',
            Notification.reference_id == usage.id,
            Notification.notification_type == 'overdue_usage',
            Notification.is_read == False
        ).first()
        
        if not existing:
            create_notification(
                user_id=usage.user_id,
                notification_type='overdue_usage',
                title=f"借用逾期提醒",
                message=f"您借用的物资已逾期 {overdue_days} 天，请及时归还。",
                reference_type='usage',
                reference_id=usage.id,
                priority='high'
            )
        
        user = usage.user
        if user and user.department_id:
            managers = User.query.filter(
                User.role == 'manager',
                User.department_id == user.department_id,
                User.is_active == True
            ).all()
            
            for manager in managers:
                existing_mgr = Notification.query.filter(
                    Notification.user_id == manager.id,
                    Notification.reference_type == 'usage',
                    Notification.reference_id == usage.id,
                    Notification.notification_type == 'overdue_usage_alert',
                    Notification.is_read == False
                ).first()
                
                if not existing_mgr:
                    create_notification(
                        user_id=manager.id,
                        notification_type='overdue_usage_alert',
                        title=f"员工借用逾期预警",
                        message=f"员工 {user.get_full_name()} 借用的物资已逾期 {overdue_days} 天，请注意跟进。",
                        reference_type='usage',
                        reference_id=usage.id,
                        priority='high'
                    )
    
    return len(overdue_usages)


def notify_pending_approvals():
    admins = User.query.filter(
        User.role.in_(['admin', 'manager']),
        User.is_active == True
    ).all()
    
    notified_count = 0
    for admin in admins:
        pending = get_pending_approvals(admin.id, admin.role)
        
        for approval in pending:
            existing = Notification.query.filter(
                Notification.user_id == admin.id,
                Notification.reference_type == 'approval',
                Notification.reference_id == approval.id,
                Notification.notification_type == 'pending_approval',
                Notification.is_read == False
            ).first()
            
            if not existing:
                request = approval.request
                create_notification(
                    user_id=admin.id,
                    notification_type='pending_approval',
                    title=f"待审批: {request.title}",
                    message=f"您有一个待审批的申请: {request.title}，请及时处理。",
                    reference_type='approval',
                    reference_id=approval.id,
                    priority='normal'
                )
                notified_count += 1
    
    return notified_count


def notify_maintenance_due():
    due_soon = get_due_soon_maintenance_plans(7)
    overdue = get_overdue_maintenance_plans()
    
    notified_count = 0
    
    for plan in due_soon:
        if plan.responsible_user_id:
            existing = Notification.query.filter(
                Notification.user_id == plan.responsible_user_id,
                Notification.reference_type == 'maintenance',
                Notification.reference_id == plan.id,
                Notification.notification_type == 'maintenance_due',
                Notification.is_read == False
            ).first()
            
            if not existing:
                create_notification(
                    user_id=plan.responsible_user_id,
                    notification_type='maintenance_due',
                    title=f"维护提醒: {plan.title}",
                    message=f"维护计划 {plan.title} 将于 {plan.next_maintenance_date} 到期，请提前准备。",
                    reference_type='maintenance',
                    reference_id=plan.id,
                    priority='normal'
                )
                notified_count += 1
    
    for plan in overdue:
        if plan.responsible_user_id:
            existing = Notification.query.filter(
                Notification.user_id == plan.responsible_user_id,
                Notification.reference_type == 'maintenance',
                Notification.reference_id == plan.id,
                Notification.notification_type == 'maintenance_overdue',
                Notification.is_read == False
            ).first()
            
            if not existing:
                create_notification(
                    user_id=plan.responsible_user_id,
                    notification_type='maintenance_overdue',
                    title=f"维护逾期: {plan.title}",
                    message=f"维护计划 {plan.title} 已逾期，请尽快处理。",
                    reference_type='maintenance',
                    reference_id=plan.id,
                    priority='high'
                )
                notified_count += 1
    
    return notified_count


def notify_budget_warning(department_id, amount, over_monthly=False, over_yearly=False):
    managers = User.query.filter(
        User.role.in_(['admin', 'manager']),
        User.department_id == department_id,
        User.is_active == True
    ).all()
    
    if not managers:
        managers = User.query.filter(
            User.role == 'admin',
            User.is_active == True
        ).all()
    
    notified_count = 0
    for manager in managers:
        message = f"申请金额 {amount} 超出预算限制。"
        if over_monthly:
            message += "月度预算已超额，"
        if over_yearly:
            message += "年度预算已超额，"
        message += "需要上级审批。"
        
        create_notification(
            user_id=manager.id,
            notification_type='budget_warning',
            title=f"预算预警: 申请金额超出预算",
            message=message,
            reference_type='department',
            reference_id=department_id,
            priority='high'
        )
        notified_count += 1
    
    return notified_count


def run_all_notification_checks():
    results = {
        'low_stock': notify_low_stock(),
        'overdue_usages': notify_overdue_usages(),
        'pending_approvals': notify_pending_approvals(),
        'maintenance': notify_maintenance_due()
    }
    return results
