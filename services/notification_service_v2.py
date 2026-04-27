import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from contextlib import contextmanager

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func

from models import db, Notification, User, Usage, MaintenancePlan, Inventory, Item, Request, Approval
from config import Config
from services.inventory_service import get_low_stock_items
from services.request_service import get_overdue_usages, get_pending_approvals
from services.maintenance_service import get_due_soon_maintenance_plans, get_overdue_maintenance_plans

logger = logging.getLogger(__name__)


class NotificationFrequencyLimiter:
    _cache: Dict[str, datetime] = {}
    
    @classmethod
    def _get_key(cls, user_id: int, notification_type: str, 
                reference_type: Optional[str] = None, 
                reference_id: Optional[int] = None) -> str:
        parts = [str(user_id), notification_type]
        if reference_type:
            parts.append(reference_type)
        if reference_id:
            parts.append(str(reference_id))
        return ':'.join(parts)
    
    @classmethod
    def can_send(cls, user_id: int, notification_type: str,
                 reference_type: Optional[str] = None,
                 reference_id: Optional[int] = None) -> bool:
        key = cls._get_key(user_id, notification_type, reference_type, reference_id)
        if key not in cls._cache:
            return True
        
        last_sent = cls._cache[key]
        limit_seconds = Config.NOTIFICATION_FREQUENCY_LIMIT.get(
            notification_type, 
            Config.NOTIFICATION_DEFAULT_FREQUENCY
        )
        threshold = datetime.now() - timedelta(seconds=limit_seconds)
        
        return last_sent < threshold
    
    @classmethod
    def record_sent(cls, user_id: int, notification_type: str,
                    reference_type: Optional[str] = None,
                    reference_id: Optional[int] = None):
        key = cls._get_key(user_id, notification_type, reference_type, reference_id)
        cls._cache[key] = datetime.now()
        logger.debug(f"[FrequencyLimiter] Recorded notification send: {key}")
    
    @classmethod
    def cleanup_expired(cls):
        now = datetime.now()
        expired_keys = []
        
        for key, last_sent in cls._cache.items():
            parts = key.split(':')
            notification_type = parts[1] if len(parts) > 1 else Config.NOTIFICATION_TYPE_SYSTEM
            
            limit_seconds = Config.NOTIFICATION_FREQUENCY_LIMIT.get(
                notification_type,
                Config.NOTIFICATION_DEFAULT_FREQUENCY
            )
            threshold = now - timedelta(seconds=limit_seconds * 2)
            
            if last_sent < threshold:
                expired_keys.append(key)
        
        for key in expired_keys:
            del cls._cache[key]
        
        if expired_keys:
            logger.info(f"[FrequencyLimiter] Cleaned up {len(expired_keys)} expired cache entries")


class NotificationManager:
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
    def safe_get(obj, attr, default=None):
        try:
            if obj is None:
                return default
            value = getattr(obj, attr, default)
            return value if value is not None else default
        except Exception:
            return default
    
    @staticmethod
    def build_notification_key(user_id: int, notification_type: str,
                                reference_type: Optional[str] = None,
                                reference_id: Optional[int] = None) -> tuple:
        return (user_id, notification_type, reference_type, reference_id)
    
    @staticmethod
    def check_duplicate(user_id: int, notification_type: str,
                         reference_type: Optional[str] = None,
                         reference_id: Optional[int] = None,
                         check_unread_only: bool = True) -> Tuple[bool, Optional[Notification]]:
        try:
            query = Notification.query.filter_by(
                user_id=user_id,
                notification_type=notification_type
            )
            
            if reference_type is not None:
                query = query.filter_by(reference_type=reference_type)
            if reference_id is not None:
                query = query.filter_by(reference_id=reference_id)
            
            if check_unread_only:
                query = query.filter_by(is_read=False)
            
            existing = query.order_by(Notification.created_at.desc()).first()
            
            if existing:
                logger.debug(
                    f"[DuplicateCheck] Found duplicate for user={user_id}, type={notification_type}, "
                    f"ref_type={reference_type}, ref_id={reference_id}"
                )
                return True, existing
            return False, None
            
        except SQLAlchemyError as e:
            logger.error(f"[DuplicateCheck] Database error: {str(e)}", exc_info=True)
            return False, None
    
    @staticmethod
    def check_frequency_limit(user_id: int, notification_type: str,
                              reference_type: Optional[str] = None,
                              reference_id: Optional[int] = None) -> bool:
        can_send = NotificationFrequencyLimiter.can_send(
            user_id, notification_type, reference_type, reference_id
        )
        
        if not can_send:
            logger.info(
                f"[FrequencyLimit] Blocked notification for user={user_id}, type={notification_type}"
            )
        return can_send
    
    @staticmethod
    def create_notification_batch(notifications: List[Dict[str, Any]]) -> int:
        if not notifications:
            return 0
        
        count = 0
        batch_size = Config.DB_COMMIT_BATCH_SIZE
        
        try:
            with NotificationManager.transaction_scope():
                for idx, data in enumerate(notifications):
                    notification = Notification(
                        user_id=data['user_id'],
                        notification_type=data['notification_type'],
                        title=data['title'],
                        message=data.get('message', ''),
                        reference_type=data.get('reference_type'),
                        reference_id=data.get('reference_id'),
                        priority=data.get('priority', Config.PRIORITY_NORMAL),
                        is_read=False,
                        created_at=datetime.utcnow()
                    )
                    db.session.add(notification)
                    count += 1
                    
                    if (idx + 1) % batch_size == 0:
                        db.session.commit()
                        logger.debug(f"[BatchCreate] Flushed {idx + 1} notifications")
                
                db.session.commit()
            
            logger.info(f"[BatchCreate] Successfully created {count} notifications")
            return count
            
        except Exception as e:
            logger.error(f"[BatchCreate] Failed to create notifications: {str(e)}", exc_info=True)
            raise
    
    @staticmethod
    def bulk_update_notifications(notification_ids: List[int], updates: Dict[str, Any]) -> int:
        if not notification_ids:
            return 0
        
        try:
            count = Notification.query.filter(
                Notification.id.in_(notification_ids)
            ).update(updates, synchronize_session='fetch')
            
            db.session.commit()
            logger.info(f"[BulkUpdate] Updated {count} notifications")
            return count
            
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[BulkUpdate] Failed: {str(e)}", exc_info=True)
            raise


class NotificationQueryService:
    @staticmethod
    def get_notification_by_id(notification_id: int) -> Optional[Notification]:
        try:
            return Notification.query.get(notification_id)
        except SQLAlchemyError as e:
            logger.error(f"[Query] Error getting notification by id: {str(e)}")
            return None
    
    @staticmethod
    def get_notifications_by_user(user_id: int, unread_only: bool = False,
                                   page: int = 1, per_page: int = None) -> Tuple[List[Notification], int]:
        if per_page is None:
            per_page = Config.DEFAULT_PAGE_SIZE
        
        per_page = min(per_page, Config.MAX_PAGE_SIZE)
        
        try:
            query = Notification.query.filter_by(user_id=user_id)
            
            if unread_only:
                query = query.filter_by(is_read=False)
            
            total = query.count()
            notifications = query.order_by(
                Notification.is_read.asc(),
                Notification.created_at.desc()
            ).paginate(
                page=page,
                per_page=per_page,
                error_out=False
            ).items
            
            return notifications, total
            
        except SQLAlchemyError as e:
            logger.error(f"[Query] Error getting notifications for user: {str(e)}")
            return [], 0
    
    @staticmethod
    def get_unread_count(user_id: int) -> int:
        try:
            return Notification.query.filter_by(
                user_id=user_id,
                is_read=False
            ).count()
        except SQLAlchemyError as e:
            logger.error(f"[Query] Error getting unread count: {str(e)}")
            return 0


class NotificationUpdateService:
    @staticmethod
    def mark_as_read(notification_id: int) -> bool:
        try:
            notification = NotificationQueryService.get_notification_by_id(notification_id)
            if notification:
                notification.is_read = True
                notification.read_at = datetime.utcnow()
                db.session.commit()
                logger.info(f"[Update] Marked notification {notification_id} as read")
                return True
            return False
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[Update] Error marking as read: {str(e)}")
            return False
    
    @staticmethod
    def mark_all_as_read(user_id: int) -> int:
        try:
            count = Notification.query.filter_by(
                user_id=user_id,
                is_read=False
            ).update({
                'is_read': True,
                'read_at': datetime.utcnow()
            }, synchronize_session='fetch')
            
            db.session.commit()
            logger.info(f"[Update] Marked {count} notifications as read for user {user_id}")
            return count
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[Update] Error marking all as read: {str(e)}")
            return 0
    
    @staticmethod
    def delete_notification(notification_id: int) -> bool:
        try:
            notification = NotificationQueryService.get_notification_by_id(notification_id)
            if notification:
                db.session.delete(notification)
                db.session.commit()
                logger.info(f"[Delete] Deleted notification {notification_id}")
                return True
            return False
        except SQLAlchemyError as e:
            db.session.rollback()
            logger.error(f"[Delete] Error deleting notification: {str(e)}")
            return False


class NotificationSenderService:
    @staticmethod
    def send_single_notification(
        user_id: int,
        notification_type: str,
        title: str,
        message: str,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        priority: str = Config.PRIORITY_NORMAL,
        check_duplicate: bool = True,
        check_frequency: bool = True
    ) -> Tuple[bool, str]:
        try:
            if check_duplicate:
                is_duplicate, _ = NotificationManager.check_duplicate(
                    user_id, notification_type, reference_type, reference_id,
                    check_unread_only=True
                )
                if is_duplicate:
                    return False, "duplicate"
            
            if check_frequency:
                if not NotificationManager.check_frequency_limit(
                    user_id, notification_type, reference_type, reference_id
                ):
                    return False, "frequency_limited"
            
            notification_data = {
                'user_id': user_id,
                'notification_type': notification_type,
                'title': title,
                'message': message,
                'reference_type': reference_type,
                'reference_id': reference_id,
                'priority': priority
            }
            
            NotificationManager.create_notification_batch([notification_data])
            
            NotificationFrequencyLimiter.record_sent(
                user_id, notification_type, reference_type, reference_id
            )
            
            logger.info(
                f"[SendSingle] Sent notification to user={user_id}, type={notification_type}"
            )
            return True, "success"
            
        except Exception as e:
            logger.error(f"[SendSingle] Failed: {str(e)}", exc_info=True)
            return False, f"error: {str(e)}"
    
    @staticmethod
    def get_managers_by_department(department_id: Optional[int] = None) -> List[User]:
        try:
            query = User.query.filter(
                User.role.in_(Config.MANAGER_ROLES),
                User.is_active == True
            )
            
            if department_id is not None:
                query = query.filter(
                    or_(
                        User.department_id == department_id,
                        User.role == Config.ROLE_ADMIN
                    )
                )
            
            return query.all()
            
        except SQLAlchemyError as e:
            logger.error(f"[GetManagers] Error: {str(e)}")
            return []
    
    @staticmethod
    def get_admins() -> List[User]:
        try:
            return User.query.filter(
                User.role == Config.ROLE_ADMIN,
                User.is_active == True
            ).all()
        except SQLAlchemyError as e:
            logger.error(f"[GetAdmins] Error: {str(e)}")
            return []


class NotificationGeneratorService:
    @staticmethod
    def generate_low_stock_notifications() -> Dict[str, Any]:
        results = {
            'total_items': 0,
            'notifications_sent': 0,
            'duplicates': 0,
            'errors': []
        }
        
        try:
            low_stock_items = get_low_stock_items()
            results['total_items'] = len(low_stock_items)
            
            if not low_stock_items:
                logger.info("[LowStock] No low stock items found")
                return results
            
            managers = NotificationSenderService.get_managers_by_department()
            logger.info(f"[LowStock] Found {len(managers)} managers to notify")
            
            notifications_to_send = []
            
            for item, current_quantity in low_stock_items:
                item_name = NotificationManager.safe_get(item, 'name', '未知物资')
                item_id = NotificationManager.safe_get(item, 'id')
                min_stock = NotificationManager.safe_get(item, 'min_stock', Config.STOCK_ALERT_THRESHOLD)
                
                for manager in managers:
                    is_duplicate, _ = NotificationManager.check_duplicate(
                        manager.id,
                        Config.NOTIFICATION_TYPE_LOW_STOCK,
                        Config.REFERENCE_TYPE_ITEM,
                        item_id,
                        check_unread_only=True
                    )
                    
                    if is_duplicate:
                        results['duplicates'] += 1
                        continue
                    
                    if not NotificationManager.check_frequency_limit(
                        manager.id,
                        Config.NOTIFICATION_TYPE_LOW_STOCK,
                        Config.REFERENCE_TYPE_ITEM,
                        item_id
                    ):
                        continue
                    
                    notifications_to_send.append({
                        'user_id': manager.id,
                        'notification_type': Config.NOTIFICATION_TYPE_LOW_STOCK,
                        'title': f"库存预警: {item_name} 库存不足",
                        'message': f"物资 {item_name} 当前库存为 {current_quantity}，低于最低库存 {min_stock}，请及时补充。",
                        'reference_type': Config.REFERENCE_TYPE_ITEM,
                        'reference_id': item_id,
                        'priority': Config.PRIORITY_HIGH
                    })
            
            if notifications_to_send:
                sent_count = NotificationManager.create_notification_batch(notifications_to_send)
                results['notifications_sent'] = sent_count
                
                for data in notifications_to_send:
                    NotificationFrequencyLimiter.record_sent(
                        data['user_id'],
                        data['notification_type'],
                        data.get('reference_type'),
                        data.get('reference_id')
                    )
            
            logger.info(
                f"[LowStock] Checked {results['total_items']} items, "
                f"sent {results['notifications_sent']} notifications, "
                f"skipped {results['duplicates']} duplicates"
            )
            
        except Exception as e:
            error_msg = f"Low stock notification error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            results['errors'].append(error_msg)
        
        return results
    
    @staticmethod
    def generate_overdue_usage_notifications() -> Dict[str, Any]:
        results = {
            'total_overdue': 0,
            'user_notifications': 0,
            'manager_notifications': 0,
            'duplicates': 0,
            'errors': []
        }
        
        try:
            overdue_usages = get_overdue_usages()
            results['total_overdue'] = len(overdue_usages)
            
            if not overdue_usages:
                logger.info("[OverdueUsage] No overdue usages found")
                return results
            
            notifications_to_send = []
            
            for usage in overdue_usages:
                usage_id = NotificationManager.safe_get(usage, 'id')
                user_id = NotificationManager.safe_get(usage, 'user_id')
                user = NotificationManager.safe_get(usage, 'user')
                user_name = NotificationManager.safe_get(user, 'get_full_name', lambda: '未知用户')()
                
                overdue_days = 0
                try:
                    overdue_days = usage.get_overdue_days()
                except Exception:
                    pass
                
                if user_id:
                    is_duplicate, _ = NotificationManager.check_duplicate(
                        user_id,
                        Config.NOTIFICATION_TYPE_OVERDUE_USAGE,
                        Config.REFERENCE_TYPE_USAGE,
                        usage_id,
                        check_unread_only=True
                    )
                    
                    if not is_duplicate and NotificationManager.check_frequency_limit(
                        user_id,
                        Config.NOTIFICATION_TYPE_OVERDUE_USAGE,
                        Config.REFERENCE_TYPE_USAGE,
                        usage_id
                    ):
                        notifications_to_send.append({
                            'user_id': user_id,
                            'notification_type': Config.NOTIFICATION_TYPE_OVERDUE_USAGE,
                            'title': "借用逾期提醒",
                            'message': f"您借用的物资已逾期 {overdue_days} 天，请及时归还。",
                            'reference_type': Config.REFERENCE_TYPE_USAGE,
                            'reference_id': usage_id,
                            'priority': Config.PRIORITY_HIGH
                        })
                    else:
                        results['duplicates'] += 1
                
                user_dept_id = NotificationManager.safe_get(user, 'department_id')
                if user_dept_id:
                    managers = NotificationSenderService.get_managers_by_department(user_dept_id)
                    
                    for manager in managers:
                        if manager.id == user_id:
                            continue
                        
                        is_duplicate, _ = NotificationManager.check_duplicate(
                            manager.id,
                            Config.NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT,
                            Config.REFERENCE_TYPE_USAGE,
                            usage_id,
                            check_unread_only=True
                        )
                        
                        if not is_duplicate and NotificationManager.check_frequency_limit(
                            manager.id,
                            Config.NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT,
                            Config.REFERENCE_TYPE_USAGE,
                            usage_id
                        ):
                            notifications_to_send.append({
                                'user_id': manager.id,
                                'notification_type': Config.NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT,
                                'title': "员工借用逾期预警",
                                'message': f"员工 {user_name} 借用的物资已逾期 {overdue_days} 天，请注意跟进。",
                                'reference_type': Config.REFERENCE_TYPE_USAGE,
                                'reference_id': usage_id,
                                'priority': Config.PRIORITY_HIGH
                            })
                        else:
                            results['duplicates'] += 1
            
            if notifications_to_send:
                sent_count = NotificationManager.create_notification_batch(notifications_to_send)
                
                user_count = sum(1 for n in notifications_to_send 
                               if n['notification_type'] == Config.NOTIFICATION_TYPE_OVERDUE_USAGE)
                mgr_count = sent_count - user_count
                
                results['user_notifications'] = user_count
                results['manager_notifications'] = mgr_count
                
                for data in notifications_to_send:
                    NotificationFrequencyLimiter.record_sent(
                        data['user_id'],
                        data['notification_type'],
                        data.get('reference_type'),
                        data.get('reference_id')
                    )
            
            logger.info(
                f"[OverdueUsage] Checked {results['total_overdue']} overdue items, "
                f"sent {results['user_notifications']} user notifications, "
                f"{results['manager_notifications']} manager alerts, "
                f"skipped {results['duplicates']} duplicates"
            )
            
        except Exception as e:
            error_msg = f"Overdue usage notification error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            results['errors'].append(error_msg)
        
        return results
    
    @staticmethod
    def generate_pending_approval_notifications() -> Dict[str, Any]:
        results = {
            'total_pending': 0,
            'notifications_sent': 0,
            'duplicates': 0,
            'errors': []
        }
        
        try:
            managers = NotificationSenderService.get_managers_by_department()
            notifications_to_send = []
            
            for admin in managers:
                admin_role = NotificationManager.safe_get(admin, 'role', Config.ROLE_EMPLOYEE)
                admin_id = NotificationManager.safe_get(admin, 'id')
                
                pending = get_pending_approvals(admin_id, admin_role)
                
                for approval in pending:
                    approval_id = NotificationManager.safe_get(approval, 'id')
                    request = NotificationManager.safe_get(approval, 'request')
                    request_title = NotificationManager.safe_get(request, 'title', '未知申请')
                    
                    is_duplicate, _ = NotificationManager.check_duplicate(
                        admin_id,
                        Config.NOTIFICATION_TYPE_PENDING_APPROVAL,
                        Config.REFERENCE_TYPE_APPROVAL,
                        approval_id,
                        check_unread_only=True
                    )
                    
                    if not is_duplicate and NotificationManager.check_frequency_limit(
                        admin_id,
                        Config.NOTIFICATION_TYPE_PENDING_APPROVAL,
                        Config.REFERENCE_TYPE_APPROVAL,
                        approval_id
                    ):
                        notifications_to_send.append({
                            'user_id': admin_id,
                            'notification_type': Config.NOTIFICATION_TYPE_PENDING_APPROVAL,
                            'title': f"待审批: {request_title}",
                            'message': f"您有一个待审批的申请: {request_title}，请及时处理。",
                            'reference_type': Config.REFERENCE_TYPE_APPROVAL,
                            'reference_id': approval_id,
                            'priority': Config.PRIORITY_NORMAL
                        })
                    else:
                        results['duplicates'] += 1
            
            results['total_pending'] = len(notifications_to_send) + results['duplicates']
            
            if notifications_to_send:
                sent_count = NotificationManager.create_notification_batch(notifications_to_send)
                results['notifications_sent'] = sent_count
                
                for data in notifications_to_send:
                    NotificationFrequencyLimiter.record_sent(
                        data['user_id'],
                        data['notification_type'],
                        data.get('reference_type'),
                        data.get('reference_id')
                    )
            
            logger.info(
                f"[PendingApproval] Found {results['total_pending']} pending approvals, "
                f"sent {results['notifications_sent']} notifications"
            )
            
        except Exception as e:
            error_msg = f"Pending approval notification error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            results['errors'].append(error_msg)
        
        return results
    
    @staticmethod
    def generate_maintenance_notifications() -> Dict[str, Any]:
        results = {
            'due_soon_count': 0,
            'overdue_count': 0,
            'notifications_sent': 0,
            'duplicates': 0,
            'errors': []
        }
        
        try:
            due_soon = get_due_soon_maintenance_plans(Config.MAINTENANCE_DUE_SOON_DAYS)
            overdue = get_overdue_maintenance_plans()
            
            results['due_soon_count'] = len(due_soon)
            results['overdue_count'] = len(overdue)
            
            notifications_to_send = []
            
            for plan in due_soon:
                responsible_user_id = NotificationManager.safe_get(plan, 'responsible_user_id')
                plan_id = NotificationManager.safe_get(plan, 'id')
                plan_title = NotificationManager.safe_get(plan, 'title', '未知计划')
                next_date = NotificationManager.safe_get(plan, 'next_maintenance_date')
                
                if responsible_user_id:
                    is_duplicate, _ = NotificationManager.check_duplicate(
                        responsible_user_id,
                        Config.NOTIFICATION_TYPE_MAINTENANCE_DUE,
                        Config.REFERENCE_TYPE_MAINTENANCE,
                        plan_id,
                        check_unread_only=True
                    )
                    
                    if not is_duplicate and NotificationManager.check_frequency_limit(
                        responsible_user_id,
                        Config.NOTIFICATION_TYPE_MAINTENANCE_DUE,
                        Config.REFERENCE_TYPE_MAINTENANCE,
                        plan_id
                    ):
                        notifications_to_send.append({
                            'user_id': responsible_user_id,
                            'notification_type': Config.NOTIFICATION_TYPE_MAINTENANCE_DUE,
                            'title': f"维护提醒: {plan_title}",
                            'message': f"维护计划 {plan_title} 将于 {next_date} 到期，请提前准备。",
                            'reference_type': Config.REFERENCE_TYPE_MAINTENANCE,
                            'reference_id': plan_id,
                            'priority': Config.PRIORITY_NORMAL
                        })
                    else:
                        results['duplicates'] += 1
            
            for plan in overdue:
                responsible_user_id = NotificationManager.safe_get(plan, 'responsible_user_id')
                plan_id = NotificationManager.safe_get(plan, 'id')
                plan_title = NotificationManager.safe_get(plan, 'title', '未知计划')
                
                if responsible_user_id:
                    is_duplicate, _ = NotificationManager.check_duplicate(
                        responsible_user_id,
                        Config.NOTIFICATION_TYPE_MAINTENANCE_OVERDUE,
                        Config.REFERENCE_TYPE_MAINTENANCE,
                        plan_id,
                        check_unread_only=True
                    )
                    
                    if not is_duplicate and NotificationManager.check_frequency_limit(
                        responsible_user_id,
                        Config.NOTIFICATION_TYPE_MAINTENANCE_OVERDUE,
                        Config.REFERENCE_TYPE_MAINTENANCE,
                        plan_id
                    ):
                        notifications_to_send.append({
                            'user_id': responsible_user_id,
                            'notification_type': Config.NOTIFICATION_TYPE_MAINTENANCE_OVERDUE,
                            'title': f"维护逾期: {plan_title}",
                            'message': f"维护计划 {plan_title} 已逾期，请尽快处理。",
                            'reference_type': Config.REFERENCE_TYPE_MAINTENANCE,
                            'reference_id': plan_id,
                            'priority': Config.PRIORITY_HIGH
                        })
                    else:
                        results['duplicates'] += 1
            
            if notifications_to_send:
                sent_count = NotificationManager.create_notification_batch(notifications_to_send)
                results['notifications_sent'] = sent_count
                
                for data in notifications_to_send:
                    NotificationFrequencyLimiter.record_sent(
                        data['user_id'],
                        data['notification_type'],
                        data.get('reference_type'),
                        data.get('reference_id')
                    )
            
            logger.info(
                f"[Maintenance] Found {results['due_soon_count']} due soon, "
                f"{results['overdue_count']} overdue, "
                f"sent {results['notifications_sent']} notifications"
            )
            
        except Exception as e:
            error_msg = f"Maintenance notification error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            results['errors'].append(error_msg)
        
        return results
    
    @staticmethod
    def generate_budget_warning_notifications(
        department_id: int,
        amount: float,
        over_monthly: bool = False,
        over_yearly: bool = False
    ) -> Dict[str, Any]:
        results = {
            'managers_notified': 0,
            'duplicates': 0,
            'errors': []
        }
        
        try:
            managers = NotificationSenderService.get_managers_by_department(department_id)
            
            if not managers:
                managers = NotificationSenderService.get_admins()
            
            if not managers:
                logger.warning(f"[BudgetWarning] No managers found for department {department_id}")
                return results
            
            message_parts = [f"申请金额 {amount} 超出预算限制。"]
            if over_monthly:
                message_parts.append("月度预算已超额，")
            if over_yearly:
                message_parts.append("年度预算已超额，")
            message_parts.append("需要上级审批。")
            message = "".join(message_parts)
            
            notifications_to_send = []
            
            for manager in managers:
                manager_id = NotificationManager.safe_get(manager, 'id')
                
                is_duplicate, _ = NotificationManager.check_duplicate(
                    manager_id,
                    Config.NOTIFICATION_TYPE_BUDGET_WARNING,
                    Config.REFERENCE_TYPE_DEPARTMENT,
                    department_id,
                    check_unread_only=True
                )
                
                if not is_duplicate and NotificationManager.check_frequency_limit(
                    manager_id,
                    Config.NOTIFICATION_TYPE_BUDGET_WARNING,
                    Config.REFERENCE_TYPE_DEPARTMENT,
                    department_id
                ):
                    notifications_to_send.append({
                        'user_id': manager_id,
                        'notification_type': Config.NOTIFICATION_TYPE_BUDGET_WARNING,
                        'title': "预算预警: 申请金额超出预算",
                        'message': message,
                        'reference_type': Config.REFERENCE_TYPE_DEPARTMENT,
                        'reference_id': department_id,
                        'priority': Config.PRIORITY_HIGH
                    })
                else:
                    results['duplicates'] += 1
            
            if notifications_to_send:
                sent_count = NotificationManager.create_notification_batch(notifications_to_send)
                results['managers_notified'] = sent_count
                
                for data in notifications_to_send:
                    NotificationFrequencyLimiter.record_sent(
                        data['user_id'],
                        data['notification_type'],
                        data.get('reference_type'),
                        data.get('reference_id')
                    )
            
            logger.info(
                f"[BudgetWarning] Notified {results['managers_notified']} managers, "
                f"skipped {results['duplicates']} duplicates"
            )
            
        except Exception as e:
            error_msg = f"Budget warning notification error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            results['errors'].append(error_msg)
        
        return results


class NotificationCoordinatorService:
    @staticmethod
    def run_all_notification_checks() -> Dict[str, Any]:
        logger.info("[Coordinator] Starting all notification checks...")
        
        results = {
            'low_stock': NotificationGeneratorService.generate_low_stock_notifications(),
            'overdue_usages': NotificationGeneratorService.generate_overdue_usage_notifications(),
            'pending_approvals': NotificationGeneratorService.generate_pending_approval_notifications(),
            'maintenance': NotificationGeneratorService.generate_maintenance_notifications()
        }
        
        NotificationFrequencyLimiter.cleanup_expired()
        
        total_sent = (
            results['low_stock']['notifications_sent'] +
            results['overdue_usages']['user_notifications'] +
            results['overdue_usages']['manager_notifications'] +
            results['pending_approvals']['notifications_sent'] +
            results['maintenance']['notifications_sent']
        )
        
        logger.info(f"[Coordinator] Checks completed. Total notifications sent: {total_sent}")
        
        return {
            'low_stock': results['low_stock']['notifications_sent'],
            'overdue_usages': results['overdue_usages']['user_notifications'] + results['overdue_usages']['manager_notifications'],
            'pending_approvals': results['pending_approvals']['notifications_sent'],
            'maintenance': results['maintenance']['notifications_sent'],
            'total_sent': total_sent,
            'details': results
        }


def get_notification_by_id(notification_id: int) -> Optional[Notification]:
    return NotificationQueryService.get_notification_by_id(notification_id)


def get_notifications_by_user(user_id: int, unread_only: bool = False,
                               page: int = 1, per_page: int = None) -> Tuple[List[Notification], int]:
    return NotificationQueryService.get_notifications_by_user(user_id, unread_only, page, per_page)


def get_unread_count(user_id: int) -> int:
    return NotificationQueryService.get_unread_count(user_id)


def create_notification(user_id: int, notification_type: str, title: str, message: str,
                        reference_type: str = None, reference_id: int = None,
                        priority: str = Config.PRIORITY_NORMAL) -> Optional[Notification]:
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


def mark_as_read(notification_id: int) -> bool:
    return NotificationUpdateService.mark_as_read(notification_id)


def mark_all_as_read(user_id: int) -> bool:
    count = NotificationUpdateService.mark_all_as_read(user_id)
    return count > 0


def delete_notification(notification_id: int) -> bool:
    return NotificationUpdateService.delete_notification(notification_id)


def notify_low_stock() -> int:
    result = NotificationGeneratorService.generate_low_stock_notifications()
    return result['notifications_sent']


def notify_overdue_usages() -> int:
    result = NotificationGeneratorService.generate_overdue_usage_notifications()
    return result['user_notifications'] + result['manager_notifications']


def notify_pending_approvals() -> int:
    result = NotificationGeneratorService.generate_pending_approval_notifications()
    return result['notifications_sent']


def notify_maintenance_due() -> int:
    result = NotificationGeneratorService.generate_maintenance_notifications()
    return result['notifications_sent']


def notify_budget_warning(department_id: int, amount: float,
                           over_monthly: bool = False, over_yearly: bool = False) -> int:
    result = NotificationGeneratorService.generate_budget_warning_notifications(
        department_id, amount, over_monthly, over_yearly
    )
    return result['managers_notified']


def run_all_notification_checks() -> Dict[str, Any]:
    return NotificationCoordinatorService.run_all_notification_checks()
