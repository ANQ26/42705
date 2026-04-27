import os
import logging
from logging.handlers import RotatingFileHandler

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'office-supply-management-secret-key-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'office_supply.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False
    
    UPLOAD_FOLDER = os.path.join(basedir, 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    
    MESSAGE_CHECK_INTERVAL = 60
    STOCK_ALERT_THRESHOLD = 5
    MAINTENANCE_ALERT_DAYS = 30
    MAINTENANCE_DUE_SOON_DAYS = 7
    
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100
    
    ROLE_ADMIN = 'admin'
    ROLE_MANAGER = 'manager'
    ROLE_EMPLOYEE = 'employee'
    
    ROLES = [ROLE_ADMIN, ROLE_MANAGER, ROLE_EMPLOYEE]
    MANAGER_ROLES = [ROLE_ADMIN, ROLE_MANAGER]
    
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_DRAFT = 'draft'
    STATUS_SUBMITTED = 'submitted'
    
    STATUSES = [STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED, 
                STATUS_IN_PROGRESS, STATUS_COMPLETED, STATUS_CANCELLED,
                STATUS_DRAFT, STATUS_SUBMITTED]
    
    ITEM_STATUS_ACTIVE = 'active'
    ITEM_STATUS_REPAIR = 'repair'
    ITEM_STATUS_IDLE = 'idle'
    ITEM_STATUS_SCRAPPED = 'scrapped'
    ITEM_STATUS_LOST = 'lost'
    
    ITEM_STATUSES = [ITEM_STATUS_ACTIVE, ITEM_STATUS_REPAIR, 
                     ITEM_STATUS_IDLE, ITEM_STATUS_SCRAPPED, ITEM_STATUS_LOST]
    
    BUDGET_MONTHLY = 'monthly'
    BUDGET_YEARLY = 'yearly'
    
    BUDGET_TYPES = [BUDGET_MONTHLY, BUDGET_YEARLY]
    
    OPERATION_IN = 'in'
    OPERATION_OUT = 'out'
    OPERATION_RETURN = 'return'
    OPERATION_TRANSFER = 'transfer'
    OPERATION_SCRAP = 'scrap'
    
    OPERATION_TYPES = [OPERATION_IN, OPERATION_OUT, OPERATION_RETURN, 
                       OPERATION_TRANSFER, OPERATION_SCRAP]
    
    PRIORITY_URGENT = 'urgent'
    PRIORITY_HIGH = 'high'
    PRIORITY_NORMAL = 'normal'
    PRIORITY_LOW = 'low'
    
    PRIORITIES = [PRIORITY_URGENT, PRIORITY_HIGH, PRIORITY_NORMAL, PRIORITY_LOW]
    
    NOTIFICATION_TYPE_LOW_STOCK = 'low_stock'
    NOTIFICATION_TYPE_OVERDUE_USAGE = 'overdue_usage'
    NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT = 'overdue_usage_alert'
    NOTIFICATION_TYPE_PENDING_APPROVAL = 'pending_approval'
    NOTIFICATION_TYPE_MAINTENANCE_DUE = 'maintenance_due'
    NOTIFICATION_TYPE_MAINTENANCE_OVERDUE = 'maintenance_overdue'
    NOTIFICATION_TYPE_BUDGET_WARNING = 'budget_warning'
    NOTIFICATION_TYPE_SYSTEM = 'system'
    
    NOTIFICATION_TYPES = [
        NOTIFICATION_TYPE_LOW_STOCK,
        NOTIFICATION_TYPE_OVERDUE_USAGE,
        NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT,
        NOTIFICATION_TYPE_PENDING_APPROVAL,
        NOTIFICATION_TYPE_MAINTENANCE_DUE,
        NOTIFICATION_TYPE_MAINTENANCE_OVERDUE,
        NOTIFICATION_TYPE_BUDGET_WARNING,
        NOTIFICATION_TYPE_SYSTEM
    ]
    
    REFERENCE_TYPE_ITEM = 'item'
    REFERENCE_TYPE_USAGE = 'usage'
    REFERENCE_TYPE_APPROVAL = 'approval'
    REFERENCE_TYPE_MAINTENANCE = 'maintenance'
    REFERENCE_TYPE_DEPARTMENT = 'department'
    REFERENCE_TYPE_REQUEST = 'request'
    REFERENCE_TYPE_INVENTORY = 'inventory'
    
    REFERENCE_TYPES = [
        REFERENCE_TYPE_ITEM,
        REFERENCE_TYPE_USAGE,
        REFERENCE_TYPE_APPROVAL,
        REFERENCE_TYPE_MAINTENANCE,
        REFERENCE_TYPE_DEPARTMENT,
        REFERENCE_TYPE_REQUEST,
        REFERENCE_TYPE_INVENTORY
    ]
    
    REQUEST_TYPE_PURCHASE = 'purchase'
    REQUEST_TYPE_USAGE = 'usage'
    REQUEST_TYPE_RETURN = 'return'
    REQUEST_TYPE_TRANSFER = 'transfer'
    REQUEST_TYPE_SCRAP = 'scrap'
    
    REQUEST_TYPES = [
        REQUEST_TYPE_PURCHASE,
        REQUEST_TYPE_USAGE,
        REQUEST_TYPE_RETURN,
        REQUEST_TYPE_TRANSFER,
        REQUEST_TYPE_SCRAP
    ]
    
    MAINTENANCE_TYPE_MAINTENANCE = 'maintenance'
    MAINTENANCE_TYPE_REPLACEMENT = 'replacement'
    MAINTENANCE_TYPE_INSPECTION = 'inspection'
    
    MAINTENANCE_TYPES = [
        MAINTENANCE_TYPE_MAINTENANCE,
        MAINTENANCE_TYPE_REPLACEMENT,
        MAINTENANCE_TYPE_INSPECTION
    ]
    
    CHECK_TYPE_FULL = 'full'
    CHECK_TYPE_PARTIAL = 'partial'
    
    CHECK_TYPES = [CHECK_TYPE_FULL, CHECK_TYPE_PARTIAL]
    
    CHECK_RESULT_NORMAL = 'normal'
    CHECK_RESULT_SURPLUS = 'surplus'
    CHECK_RESULT_DEFICIT = 'deficit'
    
    CHECK_RESULTS = [CHECK_RESULT_NORMAL, CHECK_RESULT_SURPLUS, CHECK_RESULT_DEFICIT]
    
    USAGE_STATUS_IN_USE = 'in_use'
    USAGE_STATUS_RETURNED = 'returned'
    
    USAGE_STATUSES = [USAGE_STATUS_IN_USE, USAGE_STATUS_RETURNED]
    
    NOTIFICATION_FREQUENCY_LIMIT = {
        NOTIFICATION_TYPE_LOW_STOCK: 3600,
        NOTIFICATION_TYPE_OVERDUE_USAGE: 3600,
        NOTIFICATION_TYPE_OVERDUE_USAGE_ALERT: 3600,
        NOTIFICATION_TYPE_PENDING_APPROVAL: 1800,
        NOTIFICATION_TYPE_MAINTENANCE_DUE: 86400,
        NOTIFICATION_TYPE_MAINTENANCE_OVERDUE: 3600,
        NOTIFICATION_TYPE_BUDGET_WARNING: 3600,
        NOTIFICATION_TYPE_SYSTEM: 60
    }
    
    NOTIFICATION_DEFAULT_FREQUENCY = 3600
    
    LOG_LEVEL = 'INFO'
    LOG_FILE = os.path.join(basedir, 'logs', 'app.log')
    LOG_MAX_BYTES = 10 * 1024 * 1024
    LOG_BACKUP_COUNT = 5
    
    DB_COMMIT_BATCH_SIZE = 100
    
    INVITE_RECEIVED = 'received'
    INVITE_SENT = 'sent'
    INVITE_LOST = 'lost'
    INVITE_DAMAGED = 'damaged'
    
    @staticmethod
    def init_app(app):
        if not app.debug:
            if not os.path.exists(os.path.dirname(Config.LOG_FILE)):
                os.makedirs(os.path.dirname(Config.LOG_FILE), exist_ok=True)
            
            file_handler = RotatingFileHandler(
                Config.LOG_FILE, 
                maxBytes=Config.LOG_MAX_BYTES,
                backupCount=Config.LOG_BACKUP_COUNT
            )
            file_handler.setFormatter(logging.Formatter(
                '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
            ))
            file_handler.setLevel(getattr(logging, Config.LOG_LEVEL.upper()))
            app.logger.addHandler(file_handler)
            
            app.logger.setLevel(getattr(logging, Config.LOG_LEVEL.upper()))
            app.logger.info('Office Supply Management System startup')
