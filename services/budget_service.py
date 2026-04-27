from models import db, Budget, BudgetUsage, Request, Department
from datetime import datetime, date
from calendar import monthrange


def get_budget_by_id(budget_id):
    return Budget.query.get(budget_id)


def get_budget_by_department_year_month(department_id, year, month=None):
    query = Budget.query.filter_by(department_id=department_id, year=year)
    if month is not None:
        query = query.filter_by(month=month)
    return query.first()


def get_all_budgets():
    return Budget.query.order_by(Budget.year.desc(), Budget.month.asc()).all()


def get_budgets_by_department(department_id):
    return Budget.query.filter_by(department_id=department_id).order_by(
        Budget.year.desc(), Budget.month.asc()
    ).all()


def get_budgets_by_year(year):
    return Budget.query.filter_by(year=year).order_by(Budget.month.asc()).all()


def create_budget(department_id, year, month, budget_type, amount):
    existing = get_budget_by_department_year_month(department_id, year, month)
    if existing:
        return None
    
    budget = Budget(
        department_id=department_id,
        year=year,
        month=month,
        budget_type=budget_type,
        amount=amount,
        used_amount=0
    )
    db.session.add(budget)
    db.session.commit()
    return budget


def update_budget(budget_id, **kwargs):
    budget = get_budget_by_id(budget_id)
    if not budget:
        return None
    
    for key, value in kwargs.items():
        if hasattr(budget, key) and key not in ['id', 'used_amount']:
            setattr(budget, key, value)
    
    db.session.commit()
    return budget


def check_budget_availability(department_id, amount, year=None, month=None):
    today = date.today()
    check_year = year or today.year
    check_month = month or today.month
    
    monthly_budget = get_budget_by_department_year_month(
        department_id, check_year, check_month
    )
    yearly_budget = get_budget_by_department_year_month(
        department_id, check_year, 0
    )
    
    result = {
        'monthly_available': True,
        'yearly_available': True,
        'monthly_remaining': None,
        'yearly_remaining': None,
        'monthly_budget': None,
        'yearly_budget': None
    }
    
    if monthly_budget:
        result['monthly_budget'] = monthly_budget
        result['monthly_remaining'] = monthly_budget.get_remaining()
        if monthly_budget.is_over_budget(amount):
            result['monthly_available'] = False
    
    if yearly_budget:
        result['yearly_budget'] = yearly_budget
        result['yearly_remaining'] = yearly_budget.get_remaining()
        if yearly_budget.is_over_budget(amount):
            result['yearly_available'] = False
    
    return result


def consume_budget(request_id, department_id, amount, year=None, month=None, description=None):
    today = date.today()
    check_year = year or today.year
    check_month = month or today.month
    
    monthly_budget = get_budget_by_department_year_month(
        department_id, check_year, check_month
    )
    yearly_budget = get_budget_by_department_year_month(
        department_id, check_year, 0
    )
    
    if monthly_budget:
        monthly_budget.used_amount += amount
        usage = BudgetUsage(
            budget_id=monthly_budget.id,
            request_id=request_id,
            amount=amount,
            usage_date=today,
            description=description or f"月度预算消耗: {amount}"
        )
        db.session.add(usage)
    
    if yearly_budget:
        yearly_budget.used_amount += amount
        usage = BudgetUsage(
            budget_id=yearly_budget.id,
            request_id=request_id,
            amount=amount,
            usage_date=today,
            description=description or f"年度预算消耗: {amount}"
        )
        db.session.add(usage)
    
    db.session.commit()
    return True


def get_budget_usage_by_request(request_id):
    return BudgetUsage.query.filter_by(request_id=request_id).all()


def get_budget_usage_report(department_id, year, month=None):
    if month:
        budget = get_budget_by_department_year_month(department_id, year, month)
        usages = BudgetUsage.query.join(Budget).filter(
            Budget.department_id == department_id,
            Budget.year == year,
            Budget.month == month
        ).order_by(BudgetUsage.usage_date.desc()).all()
    else:
        budget = get_budget_by_department_year_month(department_id, year, 0)
        usages = BudgetUsage.query.join(Budget).filter(
            Budget.department_id == department_id,
            Budget.year == year
        ).order_by(BudgetUsage.usage_date.desc()).all()
    
    return {
        'budget': budget,
        'usages': usages,
        'total_used': sum(u.amount for u in usages)
    }


def generate_monthly_budgets_for_year(department_id, year, monthly_amount, yearly_amount=None):
    for month in range(1, 13):
        existing = get_budget_by_department_year_month(department_id, year, month)
        if not existing:
            budget = Budget(
                department_id=department_id,
                year=year,
                month=month,
                budget_type='monthly',
                amount=monthly_amount,
                used_amount=0
            )
            db.session.add(budget)
    
    if yearly_amount:
        existing = get_budget_by_department_year_month(department_id, year, 0)
        if not existing:
            budget = Budget(
                department_id=department_id,
                year=year,
                month=0,
                budget_type='yearly',
                amount=yearly_amount,
                used_amount=0
            )
            db.session.add(budget)
    
    db.session.commit()
    return True


def get_department_budget_summary(year):
    departments = Department.query.all()
    summary = []
    
    for dept in departments:
        yearly_budget = get_budget_by_department_year_month(dept.id, year, 0)
        monthly_budgets = get_budgets_by_department(dept.id)
        monthly_budgets = [b for b in monthly_budgets if b.year == year and b.month > 0]
        
        total_yearly = yearly_budget.amount if yearly_budget else 0
        total_used_yearly = yearly_budget.used_amount if yearly_budget else 0
        total_monthly = sum(b.amount for b in monthly_budgets)
        total_used_monthly = sum(b.used_amount for b in monthly_budgets)
        
        summary.append({
            'department': dept,
            'yearly_budget': total_yearly,
            'yearly_used': total_used_yearly,
            'yearly_remaining': total_yearly - total_used_yearly,
            'monthly_budgets': monthly_budgets,
            'total_monthly_budget': total_monthly,
            'total_monthly_used': total_used_monthly
        })
    
    return summary
