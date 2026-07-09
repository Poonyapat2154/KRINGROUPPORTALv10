import os, calendar, io, base64
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import qrcode

BASE_DIR=os.path.abspath(os.path.dirname(__file__))
app=Flask(__name__)
app.config['SECRET_KEY']=os.environ.get('SECRET_KEY','krin-group-portal-secret')
app.config['SQLALCHEMY_DATABASE_URI']=os.environ.get('DATABASE_URL','sqlite:///'+os.path.join(BASE_DIR,'instance','portal.db')).replace('postgres://','postgresql://')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS']=False
app.config['UPLOAD_FOLDER']=os.path.join(BASE_DIR,'uploads')
os.makedirs(os.path.join(BASE_DIR,'instance'),exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'],'profile'),exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'],'docs'),exist_ok=True)

db=SQLAlchemy(app)
login_manager=LoginManager(app); login_manager.login_view='login'

class User(UserMixin, db.Model):
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(120),nullable=False)
    email=db.Column(db.String(160),unique=True,nullable=False)
    password_hash=db.Column(db.String(255),nullable=False)
    role=db.Column(db.String(30),default='employee')
    department=db.Column(db.String(100),default='General')
    position=db.Column(db.String(100),default='Staff')
    phone=db.Column(db.String(60),default='')
    photo=db.Column(db.String(255),default='')
    created_at=db.Column(db.DateTime,default=datetime.utcnow)
    def set_password(self,p): self.password_hash=generate_password_hash(p)
    def check_password(self,p): return check_password_hash(self.password_hash,p)
    @property
    def is_admin(self): return self.role=='admin'
    @property
    def is_manager(self): return self.role in ['admin','manager']

class Project(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    project_name=db.Column(db.String(180),nullable=False)
    contract_number=db.Column(db.String(120),nullable=False)
    organization=db.Column(db.String(100),default='Army')
    stakeholder=db.Column(db.String(160),default='')
    value=db.Column(db.String(100),default='')
    department=db.Column(db.String(100),default='General')
    manager=db.Column(db.String(120),default='')
    priority=db.Column(db.String(30),default='Medium')
    status=db.Column(db.String(40),default='Active')
    progress=db.Column(db.Integer,default=0)
    start_date=db.Column(db.Date,default=date.today)
    end_date=db.Column(db.Date,default=date.today)
    description=db.Column(db.Text,default='')
    created_by=db.Column(db.Integer,db.ForeignKey('user.id'))
    created_at=db.Column(db.DateTime,default=datetime.utcnow)
    updated_at=db.Column(db.DateTime,default=datetime.utcnow,onupdate=datetime.utcnow)

class Activity(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    text=db.Column(db.String(255),nullable=False)
    created_at=db.Column(db.DateTime,default=datetime.utcnow)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id'))

THAI_HOLIDAYS_2026={
    date(2026,1,1):'วันขึ้นปีใหม่', date(2026,2,12):'วันมาฆบูชา', date(2026,4,6):'วันจักรี',
    date(2026,4,13):'วันสงกรานต์', date(2026,4,14):'วันสงกรานต์', date(2026,4,15):'วันสงกรานต์',
    date(2026,5,1):'วันแรงงานแห่งชาติ', date(2026,5,4):'วันฉัตรมงคล', date(2026,5,31):'วันวิสาขบูชา',
    date(2026,7,28):'วันเฉลิมพระชนมพรรษาพระบาทสมเด็จพระเจ้าอยู่หัว', date(2026,7,29):'วันอาสาฬหบูชา',
    date(2026,7,30):'วันเข้าพรรษา', date(2026,8,12):'วันแม่แห่งชาติ', date(2026,10,13):'วันนวมินทรมหาราช',
    date(2026,10,23):'วันปิยมหาราช', date(2026,12,5):'วันพ่อแห่งชาติ', date(2026,12,10):'วันรัฐธรรมนูญ', date(2026,12,31):'วันสิ้นปี'
}

@login_manager.user_loader
def load_user(uid): return db.session.get(User,int(uid))

def log(text):
    db.session.add(Activity(text=text,user_id=current_user.id if current_user.is_authenticated else None)); db.session.commit()

def admin_required(f):
    @wraps(f)
    def wrap(*a,**kw):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('Admin only / สำหรับผู้ดูแลระบบเท่านั้น','danger'); return redirect(url_for('dashboard'))
        return f(*a,**kw)
    return wrap

def manager_required(f):
    @wraps(f)
    def wrap(*a,**kw):
        if not current_user.is_authenticated or not current_user.is_manager:
            flash('Manager/Admin only','danger'); return redirect(url_for('dashboard'))
        return f(*a,**kw)
    return wrap

@app.context_processor
def ctx():
    return {'today':date.today(),'now':datetime.now()}

@app.route('/')
def index(): return redirect(url_for('dashboard') if current_user.is_authenticated else url_for('login'))

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        u=User.query.filter_by(email=request.form['email'].lower().strip()).first()
        if u and u.check_password(request.form['password']): login_user(u); return redirect(url_for('dashboard'))
        flash('Wrong email or password','danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout(): logout_user(); return redirect(url_for('login'))

def month_calendar(y=None,m=None):
    today=date.today(); y=y or today.year; m=m or today.month
    cal=calendar.Calendar(firstweekday=6) # Sunday start
    weeks=[]
    for week in cal.monthdatescalendar(y,m):
        row=[]
        for d in week:
            row.append({'date':d,'day':d.day,'current':d.month==m,'today':d==today,'holiday':THAI_HOLIDAYS_2026.get(d)})
        weeks.append(row)
    return weeks

@app.route('/dashboard')
@login_required
def dashboard():
    org=request.args.get('org',''); status=request.args.get('status',''); priority=request.args.get('priority',''); q=request.args.get('q','')
    query=Project.query
    if org: query=query.filter_by(organization=org)
    if status: query=query.filter_by(status=status)
    if priority: query=query.filter_by(priority=priority)
    if q: query=query.filter((Project.project_name.contains(q)) | (Project.contract_number.contains(q)) | (Project.stakeholder.contains(q)))
    projects=query.order_by(Project.end_date.asc()).all()
    allp=Project.query.all(); today=date.today()
    stats={'total':len(allp),'active':sum(p.status=='Active' for p in allp),'high':sum(p.priority=='High' for p in allp),'delayed':sum(p.status=='Delayed' or (p.end_date and p.end_date<today and p.status!='Completed') for p in allp)}
    upcoming=Project.query.filter(Project.end_date>=today).order_by(Project.end_date.asc()).limit(5).all()
    holidays=[(d,n) for d,n in THAI_HOLIDAYS_2026.items() if d.month==today.month and d.year==today.year]
    return render_template('dashboard.html',projects=projects,stats=stats,upcoming=upcoming,activities=Activity.query.order_by(Activity.created_at.desc()).limit(8).all(),weeks=month_calendar(),holidays=holidays,filters={'org':org,'status':status,'priority':priority,'q':q})

@app.route('/projects')
@login_required
def projects():
    projects=Project.query.order_by(Project.updated_at.desc()).all(); return render_template('projects.html',projects=projects)

@app.route('/projects/add',methods=['GET','POST'])
@login_required
def add_project():
    if request.method=='POST':
        p=Project(
            project_name=request.form['project_name'], contract_number=request.form['contract_number'], organization=request.form.get('organization','Army'),
            stakeholder=request.form.get('stakeholder',''), value=request.form.get('value',''), department=request.form.get('department',''), manager=request.form.get('manager',''),
            priority=request.form.get('priority','Medium'), status=request.form.get('status','Active'), progress=int(request.form.get('progress') or 0),
            start_date=datetime.strptime(request.form['start_date'],'%Y-%m-%d').date(), end_date=datetime.strptime(request.form['end_date'],'%Y-%m-%d').date(),
            description=request.form.get('description',''), created_by=current_user.id)
        db.session.add(p); db.session.commit(); log(f'Added project {p.project_name} / {p.contract_number}'); return redirect(url_for('projects'))
    return render_template('project_form.html',project=None)

@app.route('/projects/<int:id>')
@login_required
def project_detail(id):
    p=Project.query.get_or_404(id); qr=make_qr(url_for('project_detail',id=p.id,_external=True)); return render_template('project_detail.html',p=p,qr=qr)

@app.route('/projects/<int:id>/edit',methods=['GET','POST'])
@login_required
def edit_project(id):
    p=Project.query.get_or_404(id)
    if not (current_user.is_manager or p.created_by==current_user.id): flash('You can edit only your own project','danger'); return redirect(url_for('project_detail',id=id))
    if request.method=='POST':
        for k in ['project_name','contract_number','organization','stakeholder','value','department','manager','priority','status','description']:
            setattr(p,k,request.form.get(k,''))
        p.progress=int(request.form.get('progress') or 0); p.start_date=datetime.strptime(request.form['start_date'],'%Y-%m-%d').date(); p.end_date=datetime.strptime(request.form['end_date'],'%Y-%m-%d').date()
        db.session.commit(); log(f'Edited project {p.project_name}'); return redirect(url_for('project_detail',id=id))
    return render_template('project_form.html',project=p)

@app.route('/projects/<int:id>/delete',methods=['POST'])
@login_required
@manager_required
def delete_project(id):
    p=Project.query.get_or_404(id); db.session.delete(p); db.session.commit(); log(f'Deleted project {p.project_name}'); return redirect(url_for('projects'))

@app.route('/gantt')
@login_required
def gantt(): return render_template('gantt.html',projects=Project.query.order_by(Project.start_date.asc()).all())

@app.route('/calendar')
@login_required
def calendar_page():
    y=int(request.args.get('year',date.today().year)); m=int(request.args.get('month',date.today().month))
    if m < 1:
        m = 12; y -= 1
    if m > 12:
        m = 1; y += 1
    prev_y, prev_m = (y-1, 12) if m == 1 else (y, m-1)
    next_y, next_m = (y+1, 1) if m == 12 else (y, m+1)
    month_projects = Project.query.filter(
        Project.end_date >= date(y, m, 1),
        Project.end_date <= date(y, m, calendar.monthrange(y, m)[1])
    ).all()
    month_holidays = [(d,n) for d,n in THAI_HOLIDAYS_2026.items() if d.year == y and d.month == m]
    return render_template(
        'calendar.html',
        weeks=month_calendar(y,m),
        year=y,
        month=m,
        month_name=calendar.month_name[m],
        prev_y=prev_y,
        prev_m=prev_m,
        next_y=next_y,
        next_m=next_m,
        holidays=month_holidays,
        projects=month_projects
    )

@app.route('/employees')
@login_required
@admin_required
def employees(): return render_template('employees.html',users=User.query.order_by(User.department,User.name).all())

@app.route('/employees/add',methods=['GET','POST'])
@login_required
@admin_required
def add_employee():
    if request.method=='POST':
        u=User(name=request.form['name'],email=request.form['email'].lower(),role=request.form['role'],department=request.form['department'],position=request.form.get('position',''),phone=request.form.get('phone',''))
        u.set_password(request.form.get('password') or 'employee123'); db.session.add(u); db.session.commit(); log(f'Added employee {u.name}'); return redirect(url_for('employees'))
    return render_template('employee_form.html',user=None)

@app.route('/employees/<int:id>/edit',methods=['GET','POST'])
@login_required
@admin_required
def edit_employee(id):
    u=User.query.get_or_404(id)
    if request.method=='POST':
        for k in ['name','email','role','department','position','phone']: setattr(u,k,request.form.get(k,''))
        if request.form.get('password'): u.set_password(request.form['password'])
        db.session.commit(); log(f'Edited employee {u.name}'); return redirect(url_for('employees'))
    return render_template('employee_form.html',user=u)

@app.route('/profile',methods=['GET','POST'])
@login_required
def profile():
    if request.method=='POST':
        current_user.name=request.form['name']; current_user.phone=request.form.get('phone',''); current_user.position=request.form.get('position','')
        f=request.files.get('photo')
        if f and f.filename:
            name=f'user_{current_user.id}_'+secure_filename(f.filename); f.save(os.path.join(app.config['UPLOAD_FOLDER'],'profile',name)); current_user.photo=name
        db.session.commit(); flash('Profile updated','success'); return redirect(url_for('profile'))
    return render_template('profile.html')

@app.route('/uploads/profile/<filename>')
def profile_upload(filename): return send_from_directory(os.path.join(app.config['UPLOAD_FOLDER'],'profile'),filename)

@app.route('/documents')
@login_required
def documents(): return render_template('documents.html')

@app.route('/activity')
@login_required
def activity(): return render_template('activity.html',activities=Activity.query.order_by(Activity.created_at.desc()).all())

@app.route('/settings')
@login_required
@admin_required
def settings(): return render_template('settings.html')

def make_qr(data):
    img=qrcode.make(data); buf=io.BytesIO(); img.save(buf); buf.seek(0)
    return base64.b64encode(buf.read()).decode('ascii')

def seed():
    db.create_all()
    if not User.query.filter_by(email='admin@kringroup.com').first():
        a=User(name='Admin User',email='admin@kringroup.com',role='admin',department='Management',position='System Administrator'); a.set_password('admin123'); db.session.add(a)
        e=User(name='Employee User',email='employee@kringroup.com',role='employee',department='Project',position='Project Staff'); e.set_password('employee123'); db.session.add(e); db.session.commit()
    if Project.query.count()==0:
        samples=[('KAT Drone Integration','KG-2026-001','Army','Royal Thai Army','12,000,000','Engineering','Admin User','High','Active',65,date(2026,7,1),date(2026,9,30)),('Naval ISR Platform','KG-2026-002','Navy','Royal Thai Navy','8,500,000','Sales','Admin User','Medium','Active',35,date(2026,7,10),date(2026,10,15)),('Air Force Sensor Upgrade','KG-2026-003','Air Force','Royal Thai Air Force','15,000,000','Procurement','Admin User','High','Delayed',45,date(2026,6,15),date(2026,8,20))]
        for s in samples: db.session.add(Project(project_name=s[0],contract_number=s[1],organization=s[2],stakeholder=s[3],value=s[4],department=s[5],manager=s[6],priority=s[7],status=s[8],progress=s[9],start_date=s[10],end_date=s[11],description='Demo project data for dashboard review.'))
        db.session.commit()

with app.app_context(): seed()

if __name__=='__main__':
    port=int(os.environ.get('PORT',5000)); app.run(host='0.0.0.0',port=port,debug=True)
