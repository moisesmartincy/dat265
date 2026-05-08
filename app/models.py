import uuid
from datetime import datetime, timedelta
from app import db, login_manager, bcrypt
from flask_login import UserMixin
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import text
import secrets

# -----------------------------------------------------------
# HELPERS PARA FLASK-LOGIN
# -----------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    user = Usuario.query.get(user_id)
    if user:
        return user
    return ClienteFinal.query.get(user_id)

# -----------------------------------------------------------
# MODELOS DE SUSCRIPCIÓN Y EMPRESA
# -----------------------------------------------------------

class Plan(db.Model):
    __tablename__ = 'planes'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)
    precio_mensual = db.Column(db.Numeric(12, 2), default=0.00)
    limite_usuarios = db.Column(db.Integer, default=1)
    limite_productos = db.Column(db.Integer, default=10)
    permite_reportes_avanzados = db.Column(db.Boolean, default=False)
    
    empresas = db.relationship('Empresa', backref='plan', lazy=True)

    def __repr__(self):
        return f'<Plan {self.nombre}>'

class Empresa(db.Model):
    __tablename__ = 'empresas'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    plan_id = db.Column(db.Integer, db.ForeignKey('planes.id'))
    
    subdominio_o_slug = db.Column(db.String(100), unique=True, nullable=False)
    nombre_comercial = db.Column(db.String(150), nullable=False)
    razon_social = db.Column(db.String(150))
    identificador_fiscal = db.Column(db.String(50), unique=True)
    logo_url = db.Column(db.Text)
    moneda_pref = db.Column(db.String(10), default='USD')
    porcentaje_impuesto = db.Column(db.Numeric(5, 2), default=0.00)
    esta_activa = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)

    # Relaciones con cascade para eliminación
    usuarios = db.relationship('Usuario', backref='empresa', lazy=True, cascade="all, delete-orphan")
    categorias = db.relationship('Categoria', backref='empresa', lazy=True, cascade="all, delete-orphan")
    productos = db.relationship('Producto', backref='empresa', lazy=True, cascade="all, delete-orphan")
    def __repr__(self):
        return f'<Empresa {self.nombre_comercial}>'

# -----------------------------------------------------------
# MODELOS DE USUARIOS INTERNOS (ADMIN / EMPLEADOS)
# -----------------------------------------------------------

class Rol(db.Model):
    __tablename__ = 'roles'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)
    
    usuarios = db.relationship('Usuario', backref='rol', lazy=True)

    def __repr__(self):
        return f'<Rol {self.nombre}>'

class Usuario(db.Model, UserMixin):
    __tablename__ = 'usuarios'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    rol_id = db.Column(db.Integer, db.ForeignKey('roles.id'))
    
    nombre_completo = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    activo = db.Column(db.Boolean, default=True)
    creado_at = db.Column(db.DateTime, default=datetime.utcnow)
    ultimo_login = db.Column(db.DateTime)
    intentos_fallidos = db.Column(db.Integer, default=0)
    bloqueado_hasta = db.Column(db.DateTime)
    token_recuperacion = db.Column(db.String(100))
    token_expira = db.Column(db.DateTime)
    email_verificado = db.Column(db.Boolean, default=False)
    token_verificacion = db.Column(db.String(100))
    
    def get_id(self):
        return str(self.id)
    
    @property
    def tipo_usuario(self):
        return 'interno'
    
    def verificar_password(self, password):
        """Verifica si la contraseña es correcta"""
        return bcrypt.check_password_hash(self.password_hash, password)
    
    def actualizar_password(self, nueva_password):
        """Actualiza la contraseña"""
        self.password_hash = bcrypt.generate_password_hash(nueva_password).decode('utf-8')
    
    def generar_token_recuperacion(self):
        """Genera token para recuperación de contraseña"""
        self.token_recuperacion = secrets.token_urlsafe(32)
        self.token_expira = datetime.utcnow() + timedelta(hours=24)
        return self.token_recuperacion
    
    def verificar_token_recuperacion(self, token):
        """Verifica si el token de recuperación es válido"""
        return (self.token_recuperacion == token and 
                self.token_expira and 
                self.token_expira > datetime.utcnow())
    
    def reiniciar_intentos_fallidos(self):
        """Reinicia el contador de intentos fallidos"""
        self.intentos_fallidos = 0
        self.bloqueado_hasta = None
    
    def incrementar_intento_fallido(self):
        """Incrementa el contador de intentos fallidos"""
        self.intentos_fallidos += 1
        if self.intentos_fallidos >= 5:
            self.bloqueado_hasta = datetime.utcnow() + timedelta(minutes=15)
    
    def esta_bloqueado(self):
        """Verifica si el usuario está bloqueado"""
        if self.bloqueado_hasta:
            return self.bloqueado_hasta > datetime.utcnow()
        return False

    def __repr__(self):
        return f'<Usuario {self.email}>'

# -----------------------------------------------------------
# MODELO CLIENTE FINAL (TIENDA)
# -----------------------------------------------------------

class ClienteFinal(db.Model, UserMixin):
    __tablename__ = 'clientes_finales'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    nombre = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.Text)
    telefono = db.Column(db.String(20))
    direccion_defecto = db.Column(db.Text)
    es_generico = db.Column(db.Boolean, default=False)
    activo = db.Column(db.Boolean, default=True)
    creado_at = db.Column(db.DateTime, default=datetime.utcnow)
    ultimo_login = db.Column(db.DateTime)
    intentos_fallidos = db.Column(db.Integer, default=0)
    bloqueado_hasta = db.Column(db.DateTime)
    token_recuperacion = db.Column(db.String(100))
    token_expira = db.Column(db.DateTime)
    email_verificado = db.Column(db.Boolean, default=False)
    
    def get_id(self):
        return str(self.id)

    @property
    def tipo_usuario(self):
        return 'cliente'
    
    def verificar_password(self, password):
        """Verifica si la contraseña es correcta"""
        if self.password_hash:
            return bcrypt.check_password_hash(self.password_hash, password)
        return False
    
    def actualizar_password(self, nueva_password):
        """Actualiza la contraseña"""
        self.password_hash = bcrypt.generate_password_hash(nueva_password).decode('utf-8')
    
    def generar_token_recuperacion(self):
        """Genera token para recuperación de contraseña"""
        self.token_recuperacion = secrets.token_urlsafe(32)
        self.token_expira = datetime.utcnow() + timedelta(hours=24)
        return self.token_recuperacion
    
    def verificar_token_recuperacion(self, token):
        """Verifica si el token de recuperación es válido"""
        return (self.token_recuperacion == token and 
                self.token_expira and 
                self.token_expira > datetime.utcnow())
    
    def reiniciar_intentos_fallidos(self):
        """Reinicia el contador de intentos fallidos"""
        self.intentos_fallidos = 0
        self.bloqueado_hasta = None
    
    def incrementar_intento_fallido(self):
        """Incrementa el contador de intentos fallidos"""
        self.intentos_fallidos += 1
        if self.intentos_fallidos >= 5:
            self.bloqueado_hasta = datetime.utcnow() + timedelta(minutes=15)
    
    def esta_bloqueado(self):
        """Verifica si el usuario está bloqueado"""
        if self.bloqueado_hasta:
            return self.bloqueado_hasta > datetime.utcnow()
        return False

    def __repr__(self):
        return f'<Cliente {self.email}>'

# -----------------------------------------------------------
# MODELOS DE PRODUCTOS Y CATEGORÍAS
# -----------------------------------------------------------

class Categoria(db.Model):
    __tablename__ = 'categorias'
    
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    nombre = db.Column(db.String(100), nullable=False)
    activo = db.Column(db.Boolean, default=True)

class Producto(db.Model):
    __tablename__ = 'productos'

    id = db.Column(UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()"), default=uuid.uuid4)
    empresa_id = db.Column(UUID(as_uuid=True), db.ForeignKey('empresas.id', ondelete='CASCADE'))
    categoria_id = db.Column(db.Integer, db.ForeignKey('categorias.id'))
    
    nombre = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text)
    precio_venta = db.Column(db.Numeric(12, 2), nullable=False)
    imagen_principal_url = db.Column(db.Text)
    activo = db.Column(db.Boolean, default=True)