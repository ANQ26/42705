from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.urls import url_parse
from datetime import datetime, date, timedelta

from config import Config
from models import db, User, Department, Category, Item, Inventory, Request, Approval
from models import Usage, MaintenancePlan, MaintenanceRecord, Notification, InventoryCheck
from forms import LoginForm, RegistrationForm, DepartmentForm, UserForm, CategoryForm
from forms import ItemForm, InventoryForm, RequestForm, BudgetForm, InventoryCheckForm
from forms import MaintenancePlanForm, ApprovalForm

from services import user_service, inventory_service, request_service, budget_service
from services import check_service, maintenance_service, notification_service

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录后再访问此页面。'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.context_processor
def inject_globals():
    unread_count = 0
    if current_user.is_authenticated:
        unread_count = notification_service.get_unread_count(current_user.id)
    return dict(
        now=datetime.now(),
        unread_count=unread_count,
        Config=Config
    )


@app.route('/')
@app.route('/dashboard')
@login_required
def dashboard():
    from sqlalchemy import func
    
    total_items = Item.query.count()
    total_inventory = db.session.query(func.sum(Inventory.quantity)).scalar() or 0
    total_users = User.query.filter_by(is_active=True).count()
    total_departments = Department.query.count()
    
    pending_requests = Request.query.filter_by(status='pending').count()
    pending_approvals = Approval.query.filter_by(status='pending').count()
    recent_usages = Usage.query.order_by(Usage.created_at.desc()).limit(5).all()
    low_stock = inventory_service.get_low_stock_items()
    
    notifications = notification_service.get_notifications_by_user(current_user.id, unread_only=True)[:10]
    
    maintenance_data = maintenance_service.get_maintenance_dashboard_data()
    
    overdue_usages = request_service.get_overdue_usages()
    
    return render_template('dashboard.html',
        total_items=total_items,
        total_inventory=total_inventory,
        total_users=total_users,
        total_departments=total_departments,
        pending_requests=pending_requests,
        pending_approvals=pending_approvals,
        recent_usages=recent_usages,
        low_stock=low_stock,
        notifications=notifications,
        maintenance_data=maintenance_data,
        overdue_usages=overdue_usages
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = user_service.get_user_by_username(form.username.data)
        if user is None or not user.check_password(form.password.data):
            flash('用户名或密码无效。', 'danger')
            return redirect(url_for('login'))
        if not user.is_active:
            flash('用户账户已被禁用。', 'danger')
            return redirect(url_for('login'))
        
        login_user(user, remember=form.remember_me.data)
        next_page = request.args.get('next')
        if not next_page or url_parse(next_page).netloc != '':
            next_page = url_for('dashboard')
        return redirect(next_page)
    
    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        user = user_service.create_user(
            username=form.username.data,
            email=form.email.data,
            password=form.password.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data
        )
        flash('恭喜，您已成功注册！', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html', form=form)


@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')


@app.route('/departments')
@login_required
def departments():
    depts = user_service.get_all_departments()
    return render_template('departments/list.html', departments=depts)


@app.route('/departments/create', methods=['GET', 'POST'])
@login_required
def create_department():
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('departments'))
    
    form = DepartmentForm()
    if form.validate_on_submit():
        dept = user_service.create_department(
            name=form.name.data,
            description=form.description.data
        )
        if dept:
            flash('部门创建成功。', 'success')
            return redirect(url_for('departments'))
        else:
            flash('部门名称已存在。', 'danger')
    
    return render_template('departments/form.html', form=form, title='创建部门')


@app.route('/departments/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_department(id):
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('departments'))
    
    dept = user_service.get_department_by_id(id)
    if not dept:
        flash('部门不存在。', 'danger')
        return redirect(url_for('departments'))
    
    form = DepartmentForm(obj=dept)
    if form.validate_on_submit():
        user_service.update_department(id, name=form.name.data, description=form.description.data)
        flash('部门更新成功。', 'success')
        return redirect(url_for('departments'))
    
    return render_template('departments/form.html', form=form, title='编辑部门')


@app.route('/users')
@login_required
def users():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('dashboard'))
    
    users_list = user_service.get_all_users()
    return render_template('users/list.html', users=users_list)


@app.route('/users/create', methods=['GET', 'POST'])
@login_required
def create_user():
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('users'))
    
    form = UserForm()
    if form.validate_on_submit():
        dept_id = form.department_id.data if form.department_id.data > 0 else None
        existing = user_service.get_user_by_username(form.username.data)
        if existing:
            flash('用户名已存在。', 'danger')
            return render_template('users/form.html', form=form, title='创建用户')
        
        user = User(
            username=form.username.data,
            email=form.email.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            role=form.role.data,
            department_id=dept_id,
            is_active=form.is_active.data
        )
        user.set_password('123456')
        db.session.add(user)
        db.session.commit()
        flash('用户创建成功，默认密码：123456', 'success')
        return redirect(url_for('users'))
    
    return render_template('users/form.html', form=form, title='创建用户')


@app.route('/users/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_user(id):
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('users'))
    
    user = user_service.get_user_by_id(id)
    if not user:
        flash('用户不存在。', 'danger')
        return redirect(url_for('users'))
    
    form = UserForm(obj=user)
    if form.validate_on_submit():
        dept_id = form.department_id.data if form.department_id.data > 0 else None
        user_service.update_user(
            id,
            username=form.username.data,
            email=form.email.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            role=form.role.data,
            department_id=dept_id,
            is_active=form.is_active.data
        )
        flash('用户更新成功。', 'success')
        return redirect(url_for('users'))
    
    return render_template('users/form.html', form=form, title='编辑用户')


@app.route('/categories')
@login_required
def categories():
    categories = inventory_service.get_all_categories()
    return render_template('categories/list.html', categories=categories)


@app.route('/categories/create', methods=['GET', 'POST'])
@login_required
def create_category():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('categories'))
    
    form = CategoryForm()
    if form.validate_on_submit():
        cat = inventory_service.create_category(
            name=form.name.data,
            code=form.code.data,
            parent_id=form.parent_id.data,
            description=form.description.data,
            is_high_consumption=form.is_high_consumption.data,
            replacement_cycle_days=form.replacement_cycle_days.data
        )
        if cat:
            flash('分类创建成功。', 'success')
            return redirect(url_for('categories'))
        else:
            flash('分类代码已存在。', 'danger')
    
    return render_template('categories/form.html', form=form, title='创建分类')


@app.route('/categories/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_category(id):
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('categories'))
    
    cat = inventory_service.get_category_by_id(id)
    if not cat:
        flash('分类不存在。', 'danger')
        return redirect(url_for('categories'))
    
    form = CategoryForm(obj=cat)
    if form.validate_on_submit():
        inventory_service.update_category(
            id,
            name=form.name.data,
            code=form.code.data,
            parent_id=form.parent_id.data,
            description=form.description.data,
            is_high_consumption=form.is_high_consumption.data,
            replacement_cycle_days=form.replacement_cycle_days.data
        )
        flash('分类更新成功。', 'success')
        return redirect(url_for('categories'))
    
    return render_template('categories/form.html', form=form, title='编辑分类')


@app.route('/items')
@login_required
def items():
    items_list = inventory_service.get_all_items()
    return render_template('items/list.html', items=items_list)


@app.route('/items/<int:id>')
@login_required
def view_item(id):
    item = inventory_service.get_item_by_id(id)
    if not item:
        flash('物资不存在。', 'danger')
        return redirect(url_for('items'))
    
    inventories = inventory_service.get_inventories_by_item(id)
    operations = inventory_service.get_operation_logs_by_type(None)
    operations = [o for o in operations if o.inventory and o.inventory.item_id == id][:20]
    
    return render_template('items/view.html', item=item, inventories=inventories, operations=operations)


@app.route('/items/create', methods=['GET', 'POST'])
@login_required
def create_item():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('items'))
    
    form = ItemForm()
    if form.validate_on_submit():
        item = inventory_service.create_item(
            name=form.name.data,
            code=form.code.data,
            category_id=form.category_id.data,
            specification=form.specification.data,
            unit=form.unit.data,
            unit_price=form.unit_price.data,
            description=form.description.data,
            min_stock=form.min_stock.data,
            max_stock=form.max_stock.data,
            status=form.status.data
        )
        if item:
            flash('物资创建成功。', 'success')
            return redirect(url_for('items'))
        else:
            flash('物资编码已存在。', 'danger')
    
    return render_template('items/form.html', form=form, title='创建物资')


@app.route('/items/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_item(id):
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('items'))
    
    item = inventory_service.get_item_by_id(id)
    if not item:
        flash('物资不存在。', 'danger')
        return redirect(url_for('items'))
    
    form = ItemForm(obj=item)
    if form.validate_on_submit():
        inventory_service.update_item(
            id,
            name=form.name.data,
            code=form.code.data,
            category_id=form.category_id.data,
            specification=form.specification.data,
            unit=form.unit.data,
            unit_price=form.unit_price.data,
            description=form.description.data,
            min_stock=form.min_stock.data,
            max_stock=form.max_stock.data,
            status=form.status.data
        )
        flash('物资更新成功。', 'success')
        return redirect(url_for('items'))
    
    return render_template('items/form.html', form=form, title='编辑物资')


@app.route('/inventories')
@login_required
def inventories():
    invs = inventory_service.get_all_inventories()
    return render_template('inventories/list.html', inventories=invs)


@app.route('/inventories/create', methods=['GET', 'POST'])
@login_required
def create_inventory():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('inventories'))
    
    form = InventoryForm()
    if form.validate_on_submit():
        inv = inventory_service.create_inventory(
            item_id=form.item_id.data,
            quantity=form.quantity.data,
            department_id=current_user.department_id,
            location=form.location.data,
            batch_number=form.batch_number.data,
            purchase_date=form.purchase_date.data,
            expiry_date=form.expiry_date.data
        )
        flash('库存创建成功。', 'success')
        return redirect(url_for('inventories'))
    
    return render_template('inventories/form.html', form=form, title='入库登记')


@app.route('/requests')
@login_required
def requests():
    if current_user.is_manager():
        reqs = request_service.get_all_requests()
    else:
        reqs = request_service.get_requests_by_user(current_user.id)
    return render_template('requests/list.html', requests=reqs)


@app.route('/requests/<int:id>')
@login_required
def view_request(id):
    req = request_service.get_request_by_id(id)
    if not req:
        flash('申请不存在。', 'danger')
        return redirect(url_for('requests'))
    
    items = request_service.get_request_items(id)
    approvals = req.approvals.all()
    
    return render_template('requests/view.html', request=req, items=items, approvals=approvals)


@app.route('/requests/create', methods=['GET', 'POST'])
@login_required
def create_request():
    form = RequestForm()
    if form.validate_on_submit():
        req = request_service.create_request(
            request_type=form.request_type.data,
            title=form.title.data,
            creator_id=current_user.id,
            department_id=current_user.department_id,
            description=form.description.data,
            priority=form.priority.data,
            expected_date=form.expected_date.data
        )
        
        if form.request_type.data in ['purchase', 'usage'] and req.total_amount > 0:
            from services.budget_service import check_budget_availability
            budget_check = check_budget_availability(
                current_user.department_id, req.total_amount
            )
            
            if not budget_check['monthly_available'] or not budget_check['yearly_available']:
                req.is_over_budget = True
                db.session.commit()
        
        managers = user_service.get_managers()
        manager_ids = [m.id for m in managers if m.id != current_user.id]
        if manager_ids:
            request_service.create_approvals_for_request(req.id, manager_ids, [1] * len(manager_ids))
        
        flash('申请创建成功，等待审批。', 'success')
        return redirect(url_for('view_request', id=req.id))
    
    return render_template('requests/form.html', form=form, title='创建申请')


@app.route('/requests/<int:id>/add-item', methods=['POST'])
@login_required
def add_request_item(id):
    req = request_service.get_request_by_id(id)
    if not req or req.creator_id != current_user.id or req.status != 'pending':
        flash('无法添加项目。', 'danger')
        return redirect(url_for('view_request', id=id))
    
    item_id = request.form.get('item_id', 0, type=int)
    quantity = request.form.get('quantity', 0, type=int)
    
    if quantity <= 0:
        flash('数量必须大于0。', 'danger')
        return redirect(url_for('view_request', id=id))
    
    item = inventory_service.get_item_by_id(item_id) if item_id > 0 else None
    
    request_service.add_request_item(
        request_id=id,
        item_id=item_id,
        item_name=item.name if item else request.form.get('item_name', ''),
        specification=item.specification if item else request.form.get('specification', ''),
        unit=item.unit if item else request.form.get('unit', '个'),
        quantity=quantity,
        unit_price=item.unit_price if item else request.form.get('unit_price', 0, type=float),
        reason=request.form.get('reason', '')
    )
    
    flash('项目添加成功。', 'success')
    return redirect(url_for('view_request', id=id))


@app.route('/approvals')
@login_required
def approvals():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('dashboard'))
    
    pending = request_service.get_pending_approvals(current_user.id, current_user.role)
    return render_template('approvals/list.html', pending=pending)


@app.route('/approvals/<int:id>/process', methods=['GET', 'POST'])
@login_required
def process_approval(id):
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('approvals'))
    
    approval = Approval.query.get(id)
    if not approval or approval.approver_id != current_user.id:
        flash('审批不存在或您没有权限。', 'danger')
        return redirect(url_for('approvals'))
    
    form = ApprovalForm()
    if form.validate_on_submit():
        request_service.process_approval(
            approval_id=id,
            approver_id=current_user.id,
            status=form.status.data,
            comment=form.comment.data
        )
        flash('审批处理完成。', 'success')
        return redirect(url_for('approvals'))
    
    return render_template('approvals/form.html', form=form, approval=approval, title='处理审批')


@app.route('/budgets')
@login_required
def budgets():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('dashboard'))
    
    year = request.args.get('year', date.today().year, type=int)
    summary = budget_service.get_department_budget_summary(year)
    
    return render_template('budgets/list.html', summary=summary, current_year=year)


@app.route('/budgets/create', methods=['GET', 'POST'])
@login_required
def create_budget():
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('budgets'))
    
    form = BudgetForm()
    if form.validate_on_submit():
        budget = budget_service.create_budget(
            department_id=form.department_id.data,
            year=form.year.data,
            month=form.month.data,
            budget_type=form.budget_type.data,
            amount=form.amount.data
        )
        if budget:
            flash('预算创建成功。', 'success')
            return redirect(url_for('budgets'))
        else:
            flash('该部门此期间的预算已存在。', 'danger')
    
    return render_template('budgets/form.html', form=form, title='创建预算')


@app.route('/checks')
@login_required
def checks():
    checks_list = check_service.get_all_checks()
    return render_template('checks/list.html', checks=checks_list)


@app.route('/checks/<int:id>')
@login_required
def view_check(id):
    check = check_service.get_check_by_id(id)
    if not check:
        flash('盘点不存在。', 'danger')
        return redirect(url_for('checks'))
    
    report = check_service.get_check_report(id)
    return render_template('checks/view.html', check=check, report=report)


@app.route('/checks/create', methods=['GET', 'POST'])
@login_required
def create_check():
    form = InventoryCheckForm()
    if form.validate_on_submit():
        check = check_service.create_inventory_check(
            title=form.title.data,
            department_id=current_user.department_id,
            checker_id=current_user.id,
            check_type=form.check_type.data,
            check_date=form.check_date.data,
            notes=form.notes.data
        )
        flash('盘点创建成功。', 'success')
        return redirect(url_for('view_check', id=check.id))
    
    return render_template('checks/form.html', form=form, title='创建盘点')


@app.route('/checks/<int:id>/submit', methods=['POST'])
@login_required
def submit_check(id):
    check = check_service.get_check_by_id(id)
    if not check or check.checker_id != current_user.id:
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('checks'))
    
    check_service.submit_check(id)
    flash('盘点已提交。', 'success')
    return redirect(url_for('view_check', id=id))


@app.route('/maintenance/plans')
@login_required
def maintenance_plans():
    plans = maintenance_service.get_active_maintenance_plans()
    due_soon = maintenance_service.get_due_soon_maintenance_plans(7)
    overdue = maintenance_service.get_overdue_maintenance_plans()
    
    return render_template('maintenance/plans.html', plans=plans, due_soon=due_soon, overdue=overdue)


@app.route('/maintenance/plans/create', methods=['GET', 'POST'])
@login_required
def create_maintenance_plan():
    if not current_user.is_manager():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('maintenance_plans'))
    
    form = MaintenancePlanForm()
    if form.validate_on_submit():
        plan = maintenance_service.create_maintenance_plan(
            item_id=form.item_id.data if form.item_id.data > 0 else None,
            inventory_id=form.inventory_id.data if form.inventory_id.data > 0 else None,
            plan_type=form.plan_type.data,
            title=form.title.data,
            cycle_days=form.cycle_days.data,
            start_date=form.start_date.data,
            description=form.description.data,
            responsible_user_id=form.responsible_user_id.data if form.responsible_user_id.data > 0 else None,
            priority=form.priority.data
        )
        flash('维护计划创建成功。', 'success')
        return redirect(url_for('maintenance_plans'))
    
    return render_template('maintenance/plan_form.html', form=form, title='创建维护计划')


@app.route('/maintenance/records')
@login_required
def maintenance_records():
    records = maintenance_service.get_all_maintenance_records(50)
    return render_template('maintenance/records.html', records=records)


@app.route('/notifications')
@login_required
def notifications():
    all_notifications = notification_service.get_notifications_by_user(current_user.id)
    return render_template('notifications/list.html', notifications=all_notifications)


@app.route('/notifications/<int:id>/read', methods=['POST'])
@login_required
def mark_notification_read(id):
    notification_service.mark_as_read(id)
    return jsonify({'success': True})


@app.route('/notifications/read-all', methods=['POST'])
@login_required
def mark_all_notifications_read():
    notification_service.mark_all_as_read(current_user.id)
    return jsonify({'success': True})


@app.route('/run-checks', methods=['POST'])
@login_required
def run_notification_checks():
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('dashboard'))
    
    results = notification_service.run_all_notification_checks()
    flash(f"检查完成: 库存预警 {results['low_stock']} 条, 逾期借用 {results['overdue_usages']} 条, 待审批 {results['pending_approvals']} 条, 维护提醒 {results['maintenance']} 条", 'success')
    return redirect(url_for('dashboard'))


@app.cli.command('init-db')
def init_db():
    with app.app_context():
        db.create_all()
        print('数据库表创建完成。')


@app.cli.command('create-admin')
def create_admin():
    with app.app_context():
        dept = user_service.create_department('管理部', '公司管理部门')
        
        admin = user_service.create_user(
            username='admin',
            email='admin@example.com',
            password='admin123',
            first_name='系统',
            last_name='管理员',
            role='admin',
            department_id=dept.id if dept else None
        )
        
        manager = user_service.create_user(
            username='manager',
            email='manager@example.com',
            password='manager123',
            first_name='部门',
            last_name='经理',
            role='manager',
            department_id=dept.id if dept else None
        )
        
        employee = user_service.create_user(
            username='employee',
            email='employee@example.com',
            password='employee123',
            first_name='普通',
            last_name='员工',
            role='employee',
            department_id=dept.id if dept else None
        )
        
        print('示例用户创建完成:')
        print('管理员: admin / admin123')
        print('经理: manager / manager123')
        print('员工: employee / employee123')


@app.cli.command('create-sample-data')
def create_sample_data():
    with app.app_context():
        print('正在创建示例数据...')
        
        dept1 = user_service.create_department('技术部', '技术开发部门')
        dept2 = user_service.create_department('市场部', '市场营销部门')
        
        cat1 = inventory_service.create_category('办公文具', 'OFFICE001', description='日常办公文具')
        cat2 = inventory_service.create_category('IT设备', 'IT001', description='计算机及外设')
        cat3 = inventory_service.create_category('高损耗用品', 'HIGH001', is_high_consumption=True, replacement_cycle_days=90)
        
        item1 = inventory_service.create_item(
            name='中性笔(黑)', code='PEN001', category_id=cat1.id,
            specification='0.5mm', unit='支', unit_price=1.5, min_stock=50
        )
        item2 = inventory_service.create_item(
            name='A4打印纸', code='PAPER001', category_id=cat1.id,
            specification='500张/包', unit='包', unit_price=25.0, min_stock=20
        )
        item3 = inventory_service.create_item(
            name='笔记本电脑', code='LAP001', category_id=cat2.id,
            specification='14寸', unit='台', unit_price=5000.0, min_stock=2
        )
        item4 = inventory_service.create_item(
            name='打印机硒鼓', code='TONER001', category_id=cat3.id,
            specification='HP 12A', unit='个', unit_price=150.0, min_stock=5
        )
        
        if item1:
            inventory_service.create_inventory(item1.id, 100, dept1.id, location='1号柜')
            inventory_service.create_inventory(item1.id, 50, dept2.id, location='A柜')
        if item2:
            inventory_service.create_inventory(item2.id, 30, dept1.id, location='2号柜')
            inventory_service.create_inventory(item2.id, 15, dept2.id, location='B柜')
        if item3:
            inventory_service.create_inventory(item3.id, 5, dept1.id, location='机房')
        if item4:
            inventory_service.create_inventory(item4.id, 3, dept1.id, location='耗材柜')
        
        print('示例数据创建完成。')


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)
