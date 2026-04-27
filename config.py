import os

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'office-supply-management-secret-key-2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'office_supply.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    UPLOAD_FOLDER = os.path.join(basedir, 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    
    MESSAGE_CHECK_INTERVAL = 60
    STOCK_ALERT_THRESHOLD = 5
    MAINTENANCE_ALERT_DAYS = 30
    
    ROLE_ADMIN = 'admin'
    ROLE_MANAGER = 'manager'
    ROLE_EMPLOYEE = 'employee'
    
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    
    ITEM_STATUS_ACTIVE = 'active'
    ITEM_STATUS_REPAIR = 'repair'
    ITEM_STATUS_IDLE = 'idle'
    ITEM_STATUS_SCRAPPED = 'scrapped'
    ITEM_STATUS_LOST = 'lost'
    
    BUDGET_MONTHLY = 'monthly'
    BUDGET_YEARLY = 'yearly'
    
    OPERATION_IN = 'in'
    OPERATION_OUT = 'out'
    OPERATION_RETURN = 'return'
    OPERATION_TRANSFER = 'transfer'
    OPERATION_SCRAP = 'scrap'
    
    INVITE_RECEIVED = 'received'
    INVITE_SENT = 'sent'
    INVITE_LOST = 'lost'
    INVITE_DAMAGED = 'damaged'
    
    @staticmethod
    def init_app(app):
        pass
