import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

from models import db, Notification, User
from config import Config

logger = logging.getLogger(__name__)

from services.notification_service_v2 import (
    NotificationManager,
    NotificationQueryService,
    NotificationUpdateService,
    NotificationSenderService,
    NotificationGeneratorService,
    NotificationCoordinatorService,
    NotificationFrequencyLimiter,
)

def get_notification_by_id(notification_id):
    return NotificationQueryService.get_notification_by_id(notification_id)

def get_notifications_by_user(user_id, unread_only=False, page=1, per_page=None):
    notifications, total = NotificationQueryService.get_notifications_by_user(
        user_id, unread_only, page, per_page
    )
    return notifications

def get_unread_count(user_id):
    return NotificationQueryService.get_unread_count(user_id)

def create_notification(user_id, notification_type, title, message,
                        reference_type=None, reference_id=None, priority='normal'):
    success, status = NotificationSenderService.send_single_notification(
        user_id, notification_type, title, message,
        reference_type, reference_id, priority,
        check_duplicate=False,
        check_frequency=False
    )
    if success:
        return Notification.query.filter_by(
            user_id=user_id,
            notification_type=notification_type,
            reference_type=reference_type,
            reference_id=reference_id
        ).order_by(Notification.created_at.desc()).first()
    return None

def mark_as_read(notification_id):
    return NotificationUpdateService.mark_as_read(notification_id)

def mark_all_as_read(user_id):
    count = NotificationUpdateService.mark_all_as_read(user_id)
    return count > 0

def delete_notification(notification_id):
    return NotificationUpdateService.delete_notification(notification_id)

def notify_low_stock():
    result = NotificationGeneratorService.generate_low_stock_notifications()
    return result['notifications_sent']

def notify_overdue_usages():
    result = NotificationGeneratorService.generate_overdue_usage_notifications()
    return result['user_notifications'] + result['manager_notifications']

def notify_pending_approvals():
    result = NotificationGeneratorService.generate_pending_approval_notifications()
    return result['notifications_sent']

def notify_maintenance_due():
    result = NotificationGeneratorService.generate_maintenance_notifications()
    return result['notifications_sent']

def notify_budget_warning(department_id, amount, over_monthly=False, over_yearly=False):
    result = NotificationGeneratorService.generate_budget_warning_notifications(
        department_id, amount, over_monthly, over_yearly
    )
    return result['managers_notified']

def run_all_notification_checks():
    return NotificationCoordinatorService.run_all_notification_checks()
