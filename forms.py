from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, TextAreaField
from wtforms import SelectField, IntegerField, FloatField, DateField, FileField
from wtforms.validators import DataRequired, Length, Email, EqualTo, Optional, NumberRange
from wtforms import ValidationError
from models import User, Department, Category, Item


class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 80)])
    password = PasswordField('密码', validators=[DataRequired()])
    remember_me = BooleanField('记住我')
    submit = SubmitField('登录')


class RegistrationForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 80)])
    email = StringField('邮箱', validators=[DataRequired(), Email(), Length(1, 120)])
    password = PasswordField('密码', validators=[DataRequired(), Length(6, 128)])
    password2 = PasswordField('确认密码', validators=[
        DataRequired(), EqualTo('password', message='两次密码必须一致')])
    first_name = StringField('名', validators=[Optional(), Length(1, 50)])
    last_name = StringField('姓', validators=[Optional(), Length(1, 50)])
    submit = SubmitField('注册')
    
    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError('用户名已存在')
    
    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError('邮箱已被注册')


class DepartmentForm(FlaskForm):
    name = StringField('部门名称', validators=[DataRequired(), Length(1, 100)])
    description = TextAreaField('部门描述', validators=[Optional()])
    submit = SubmitField('保存')


class UserForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 80)])
    email = StringField('邮箱', validators=[DataRequired(), Email(), Length(1, 120)])
    first_name = StringField('名', validators=[Optional(), Length(1, 50)])
    last_name = StringField('姓', validators=[Optional(), Length(1, 50)])
    role = SelectField('角色', choices=[
        ('employee', '员工'),
        ('manager', '部门经理'),
        ('admin', '管理员')
    ], validators=[DataRequired()])
    department_id = SelectField('所属部门', coerce=int, validators=[Optional()])
    is_active = BooleanField('是否激活', default=True)
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(UserForm, self).__init__(*args, **kwargs)
        self.department_id.choices = [(0, '请选择部门')] + [
            (d.id, d.name) for d in Department.query.all()
        ]


class CategoryForm(FlaskForm):
    name = StringField('分类名称', validators=[DataRequired(), Length(1, 100)])
    code = StringField('分类代码', validators=[DataRequired(), Length(1, 50)])
    parent_id = SelectField('上级分类', coerce=int, validators=[Optional()])
    description = TextAreaField('描述', validators=[Optional()])
    is_high_consumption = BooleanField('高损耗用品', default=False)
    replacement_cycle_days = IntegerField('更换周期(天)', validators=[Optional(), NumberRange(min=1)])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(CategoryForm, self).__init__(*args, **kwargs)
        self.parent_id.choices = [(0, '无(顶级分类)')] + [
            (c.id, c.name) for c in Category.query.filter_by(parent_id=None).all()
        ]


class ItemForm(FlaskForm):
    name = StringField('物资名称', validators=[DataRequired(), Length(1, 200)])
    code = StringField('物资编码', validators=[DataRequired(), Length(1, 50)])
    category_id = SelectField('所属分类', coerce=int, validators=[Optional()])
    specification = StringField('规格型号', validators=[Optional(), Length(1, 200)])
    unit = StringField('计量单位', validators=[Optional(), Length(1, 20)])
    unit_price = FloatField('单价', validators=[Optional(), NumberRange(min=0)])
    description = TextAreaField('描述', validators=[Optional()])
    min_stock = IntegerField('最低库存', validators=[Optional(), NumberRange(min=0)])
    max_stock = IntegerField('最高库存', validators=[Optional(), NumberRange(min=0)])
    status = SelectField('状态', choices=[
        ('active', '正常'),
        ('repair', '维修中'),
        ('idle', '闲置'),
        ('scrapped', '已报废')
    ], validators=[DataRequired()])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(ItemForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [(0, '请选择分类')] + [
            (c.id, c.name) for c in Category.query.all()
        ]


class InventoryForm(FlaskForm):
    item_id = SelectField('物资', coerce=int, validators=[DataRequired()])
    quantity = IntegerField('数量', validators=[DataRequired(), NumberRange(min=1)])
    location = StringField('存放位置', validators=[Optional(), Length(1, 100)])
    batch_number = StringField('批次号', validators=[Optional(), Length(1, 100)])
    purchase_date = DateField('采购日期', validators=[Optional()], format='%Y-%m-%d')
    expiry_date = DateField('有效期至', validators=[Optional()], format='%Y-%m-%d')
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(InventoryForm, self).__init__(*args, **kwargs)
        self.item_id.choices = [(i.id, f"{i.code} - {i.name}") for i in Item.query.filter_by(status='active').all()]


class RequestForm(FlaskForm):
    request_type = SelectField('申请类型', choices=[
        ('purchase', '采购申请'),
        ('usage', '领用申请'),
        ('return', '归还申请'),
        ('transfer', '调拨申请'),
        ('scrap', '报废申请')
    ], validators=[DataRequired()])
    title = StringField('申请标题', validators=[DataRequired(), Length(1, 200)])
    description = TextAreaField('申请说明', validators=[Optional()])
    priority = SelectField('优先级', choices=[
        ('low', '低'),
        ('normal', '普通'),
        ('high', '高'),
        ('urgent', '紧急')
    ], validators=[DataRequired()])
    expected_date = DateField('期望日期', validators=[Optional()], format='%Y-%m-%d')
    submit = SubmitField('提交申请')


class BudgetForm(FlaskForm):
    department_id = SelectField('部门', coerce=int, validators=[DataRequired()])
    year = IntegerField('年份', validators=[DataRequired(), NumberRange(min=2020, max=2030)])
    month = SelectField('月份', coerce=int, choices=[
        (0, '全年'), (1, '1月'), (2, '2月'), (3, '3月'), (4, '4月'),
        (5, '5月'), (6, '6月'), (7, '7月'), (8, '8月'), (9, '9月'),
        (10, '10月'), (11, '11月'), (12, '12月')
    ], validators=[DataRequired()])
    budget_type = SelectField('预算类型', choices=[
        ('monthly', '月度预算'),
        ('yearly', '年度预算')
    ], validators=[DataRequired()])
    amount = FloatField('预算金额', validators=[DataRequired(), NumberRange(min=0)])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(BudgetForm, self).__init__(*args, **kwargs)
        self.department_id.choices = [(d.id, d.name) for d in Department.query.all()]


class InventoryCheckForm(FlaskForm):
    title = StringField('盘点标题', validators=[DataRequired(), Length(1, 200)])
    check_type = SelectField('盘点类型', choices=[
        ('full', '全盘'),
        ('partial', '抽盘')
    ], validators=[DataRequired()])
    check_date = DateField('盘点日期', validators=[DataRequired()], format='%Y-%m-%d')
    notes = TextAreaField('备注', validators=[Optional()])
    submit = SubmitField('开始盘点')


class MaintenancePlanForm(FlaskForm):
    item_id = SelectField('物资', coerce=int, validators=[Optional()])
    inventory_id = SelectField('库存', coerce=int, validators=[Optional()])
    plan_type = SelectField('计划类型', choices=[
        ('maintenance', '维护'),
        ('replacement', '更换'),
        ('inspection', '检查')
    ], validators=[DataRequired()])
    title = StringField('计划标题', validators=[DataRequired(), Length(1, 200)])
    description = TextAreaField('计划描述', validators=[Optional()])
    cycle_days = IntegerField('周期(天)', validators=[DataRequired(), NumberRange(min=1)])
    start_date = DateField('开始日期', validators=[DataRequired()], format='%Y-%m-%d')
    responsible_user_id = SelectField('负责人', coerce=int, validators=[Optional()])
    priority = SelectField('优先级', choices=[
        ('low', '低'),
        ('normal', '普通'),
        ('high', '高')
    ], validators=[DataRequired()])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(MaintenancePlanForm, self).__init__(*args, **kwargs)
        self.item_id.choices = [(0, '请选择物资')] + [
            (i.id, f"{i.code} - {i.name}") for i in Item.query.filter_by(status='active').all()
        ]
        self.inventory_id.choices = [(0, '请选择库存')]
        self.responsible_user_id.choices = [(0, '请选择负责人')] + [
            (u.id, u.get_full_name()) for u in User.query.filter_by(is_active=True).all()
        ]


class ApprovalForm(FlaskForm):
    status = SelectField('审批结果', choices=[
        ('approved', '同意'),
        ('rejected', '驳回')
    ], validators=[DataRequired()])
    comment = TextAreaField('审批意见', validators=[Optional()])
    submit = SubmitField('提交审批')
