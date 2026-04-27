from datetime import datetime, timedelta
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class Department(db.Model):
    __tablename__ = 'departments'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    users = db.relationship('User', backref='department', lazy='dynamic')
    budgets = db.relationship('Budget', backref='department', lazy='dynamic')
    items = db.relationship('Inventory', backref='department', lazy='dynamic')

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    first_name = db.Column(db.String(50))
    last_name = db.Column(db.String(50))
    role = db.Column(db.String(20), nullable=False, default='employee')
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    requests = db.relationship('Request', backref='creator', lazy='dynamic', foreign_keys='Request.creator_id')
    approvals = db.relationship('Approval', backref='approver', lazy='dynamic')
    usages = db.relationship('Usage', backref='user', lazy='dynamic')
    inventory_checks = db.relationship('InventoryCheck', backref='checker', lazy='dynamic')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic')
    maintenance_plans = db.relationship('MaintenancePlan', backref='responsible_user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def is_manager(self):
        return self.role in ['admin', 'manager']
    
    def get_full_name(self):
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.username

class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    description = db.Column(db.Text)
    is_high_consumption = db.Column(db.Boolean, default=False)
    replacement_cycle_days = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    parent = db.relationship('Category', remote_side=[id], backref='children')
    items = db.relationship('Item', backref='category', lazy='dynamic')

class Item(db.Model):
    __tablename__ = 'items'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    specification = db.Column(db.String(200))
    unit = db.Column(db.String(20))
    unit_price = db.Column(db.Float, default=0)
    description = db.Column(db.Text)
    min_stock = db.Column(db.Integer, default=5)
    max_stock = db.Column(db.Integer)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    inventories = db.relationship('Inventory', backref='item', lazy='dynamic')
    maintenance_plans = db.relationship('MaintenancePlan', backref='item', lazy='dynamic')

class Inventory(db.Model):
    __tablename__ = 'inventories'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'))
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    quantity = db.Column(db.Integer, default=0)
    location = db.Column(db.String(100))
    batch_number = db.Column(db.String(100))
    purchase_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    operations = db.relationship('OperationLog', backref='inventory', lazy='dynamic')

class Budget(db.Model):
    __tablename__ = 'budgets'
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer)
    budget_type = db.Column(db.String(20), nullable=False, default='monthly')
    amount = db.Column(db.Float, nullable=False)
    used_amount = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    budget_usages = db.relationship('BudgetUsage', backref='budget', lazy='dynamic')
    
    def get_remaining(self):
        return self.amount - self.used_amount
    
    def is_over_budget(self, amount):
        return (self.used_amount + amount) > self.amount

class BudgetUsage(db.Model):
    __tablename__ = 'budget_usages'
    id = db.Column(db.Integer, primary_key=True)
    budget_id = db.Column(db.Integer, db.ForeignKey('budgets.id'))
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    amount = db.Column(db.Float, nullable=False)
    usage_date = db.Column(db.Date, default=datetime.utcnow().date)
    description = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Request(db.Model):
    __tablename__ = 'requests'
    id = db.Column(db.Integer, primary_key=True)
    request_type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    creator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    total_amount = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default='pending')
    priority = db.Column(db.String(20), default='normal')
    expected_date = db.Column(db.Date)
    is_over_budget = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    items = db.relationship('RequestItem', backref='request', lazy='dynamic')
    approvals = db.relationship('Approval', backref='request', lazy='dynamic')
    budget_usages = db.relationship('BudgetUsage', backref='request', lazy='dynamic')
    purchase = db.relationship('Purchase', backref='request', uselist=False)
    usage = db.relationship('Usage', backref='request', uselist=False)
    scrap = db.relationship('Scrap', backref='request', uselist=False)

class RequestItem(db.Model):
    __tablename__ = 'request_items'
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'))
    item_name = db.Column(db.String(200))
    specification = db.Column(db.String(200))
    unit = db.Column(db.String(20))
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, default=0)
    total_price = db.Column(db.Float, default=0)
    reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Approval(db.Model):
    __tablename__ = 'approvals'
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    approver_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    approval_level = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='pending')
    comment = db.Column(db.Text)
    approval_time = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Purchase(db.Model):
    __tablename__ = 'purchases'
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    supplier = db.Column(db.String(200))
    purchase_date = db.Column(db.Date)
    delivery_date = db.Column(db.Date)
    total_amount = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default='pending')
    invoice_number = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    items = db.relationship('PurchaseItem', backref='purchase', lazy='dynamic')

class PurchaseItem(db.Model):
    __tablename__ = 'purchase_items'
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey('purchases.id'))
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'))
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, default=0)
    total_price = db.Column(db.Float, default=0)
    received_quantity = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Usage(db.Model):
    __tablename__ = 'usages'
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    usage_date = db.Column(db.Date, default=datetime.utcnow().date)
    expected_return_date = db.Column(db.Date)
    actual_return_date = db.Column(db.Date)
    status = db.Column(db.String(20), default='in_use')
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    items = db.relationship('UsageItem', backref='usage', lazy='dynamic')
    
    def is_overdue(self):
        if self.expected_return_date and not self.actual_return_date:
            return datetime.utcnow().date() > self.expected_return_date
        return False
    
    def get_overdue_days(self):
        if self.is_overdue():
            return (datetime.utcnow().date() - self.expected_return_date).days
        return 0

class UsageItem(db.Model):
    __tablename__ = 'usage_items'
    id = db.Column(db.Integer, primary_key=True)
    usage_id = db.Column(db.Integer, db.ForeignKey('usages.id'))
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    quantity = db.Column(db.Integer, nullable=False)
    returned_quantity = db.Column(db.Integer, default=0)
    condition = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Scrap(db.Model):
    __tablename__ = 'scraps'
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('requests.id'))
    scrap_date = db.Column(db.Date, default=datetime.utcnow().date)
    reason = db.Column(db.Text)
    scrap_method = db.Column(db.String(100))
    handler = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    items = db.relationship('ScrapItem', backref='scrap', lazy='dynamic')

class ScrapItem(db.Model):
    __tablename__ = 'scrap_items'
    id = db.Column(db.Integer, primary_key=True)
    scrap_id = db.Column(db.Integer, db.ForeignKey('scraps.id'))
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    quantity = db.Column(db.Integer, nullable=False)
    original_quantity = db.Column(db.Integer)
    reason = db.Column(db.String(200))
    condition = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class OperationLog(db.Model):
    __tablename__ = 'operation_logs'
    id = db.Column(db.Integer, primary_key=True)
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    operation_type = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    balance_quantity = db.Column(db.Integer)
    reference_type = db.Column(db.String(50))
    reference_id = db.Column(db.Integer)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    operator_name = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class InventoryCheck(db.Model):
    __tablename__ = 'inventory_checks'
    id = db.Column(db.Integer, primary_key=True)
    check_no = db.Column(db.String(50), unique=True, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    checker_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    check_type = db.Column(db.String(20), default='full')
    status = db.Column(db.String(20), default='draft')
    check_date = db.Column(db.Date, default=datetime.utcnow().date)
    total_items = db.Column(db.Integer, default=0)
    normal_items = db.Column(db.Integer, default=0)
    surplus_items = db.Column(db.Integer, default=0)
    deficit_items = db.Column(db.Integer, default=0)
    surplus_amount = db.Column(db.Float, default=0)
    deficit_amount = db.Column(db.Float, default=0)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    items = db.relationship('CheckItem', backref='inventory_check', lazy='dynamic')

class CheckItem(db.Model):
    __tablename__ = 'check_items'
    id = db.Column(db.Integer, primary_key=True)
    inventory_check_id = db.Column(db.Integer, db.ForeignKey('inventory_checks.id'))
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    item_name = db.Column(db.String(200))
    specification = db.Column(db.String(200))
    unit = db.Column(db.String(20))
    unit_price = db.Column(db.Float, default=0)
    book_quantity = db.Column(db.Integer, nullable=False)
    actual_quantity = db.Column(db.Integer, nullable=False)
    difference_quantity = db.Column(db.Integer, default=0)
    difference_amount = db.Column(db.Float, default=0)
    check_result = db.Column(db.String(20), default='normal')
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class MaintenancePlan(db.Model):
    __tablename__ = 'maintenance_plans'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'))
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    plan_type = db.Column(db.String(20), default='replacement')
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    cycle_days = db.Column(db.Integer, default=90)
    start_date = db.Column(db.Date, default=datetime.utcnow().date)
    next_maintenance_date = db.Column(db.Date)
    responsible_user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    status = db.Column(db.String(20), default='active')
    priority = db.Column(db.String(20), default='normal')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    records = db.relationship('MaintenanceRecord', backref='plan', lazy='dynamic')
    
    def is_due_soon(self, days=7):
        if self.next_maintenance_date:
            today = datetime.utcnow().date()
            delta = self.next_maintenance_date - today
            return 0 <= delta.days <= days
        return False
    
    def is_overdue(self):
        if self.next_maintenance_date:
            return datetime.utcnow().date() > self.next_maintenance_date
        return False

class MaintenanceRecord(db.Model):
    __tablename__ = 'maintenance_records'
    id = db.Column(db.Integer, primary_key=True)
    maintenance_plan_id = db.Column(db.Integer, db.ForeignKey('maintenance_plans.id'))
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventories.id'))
    record_type = db.Column(db.String(20), default='maintenance')
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    maintenance_date = db.Column(db.Date, default=datetime.utcnow().date)
    cost = db.Column(db.Float, default=0)
    vendor = db.Column(db.String(200))
    technician = db.Column(db.String(100))
    condition_before = db.Column(db.String(200))
    condition_after = db.Column(db.String(200))
    result = db.Column(db.String(50))
    next_maintenance_date = db.Column(db.Date)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    notification_type = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text)
    reference_type = db.Column(db.String(50))
    reference_id = db.Column(db.Integer)
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime)
    priority = db.Column(db.String(20), default='normal')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def mark_as_read(self):
        self.is_read = True
        self.read_at = datetime.utcnow()
