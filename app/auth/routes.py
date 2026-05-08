import re
import secrets
from datetime import datetime, timedelta
from flask import render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, current_user, login_required
from app import db, bcrypt, mail
from app.auth import auth_bp
from app.models import Usuario, ClienteFinal, Empresa, Plan, Rol, Categoria
from flask_mail import Message

# ============================================
# FUNCIONES DE UTILIDAD
# ============================================

def validar_fortaleza_contrasena(password):
    """Valida que la contraseña sea segura"""
    errores = []
    
    if len(password) < 8:
        errores.append("La contraseña debe tener al menos 8 caracteres")
    if not re.search(r"[A-Z]", password):
        errores.append("La contraseña debe contener al menos una mayúscula")
    if not re.search(r"[a-z]", password):
        errores.append("La contraseña debe contener al menos una minúscula")
    if not re.search(r"[0-9]", password):
        errores.append("La contraseña debe contener al menos un número")
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", password):
        errores.append("La contraseña debe contener al menos un carácter especial")
    
    return len(errores) == 0, errores

def verificar_intentos_fallidos(email):
    """Protección básica contra fuerza bruta usando sesión"""
    key = f'login_fails_{email}'
    
    if key not in session:
        session[key] = {'count': 0, 'time': datetime.now().isoformat()}
    
    fails = session[key]
    fails_time = datetime.fromisoformat(fails['time'])
    
    # Si hay más de 5 intentos en menos de 15 minutos, bloquear
    if fails['count'] >= 5:
        time_diff = datetime.now() - fails_time
        if time_diff < timedelta(minutes=15):
            return False, "Demasiados intentos fallidos. Por favor, espera 15 minutos antes de intentar nuevamente."
    
    return True, ""

def registrar_intento_fallido(email):
    """Registra un intento fallido de login"""
    key = f'login_fails_{email}'
    
    if key not in session:
        session[key] = {'count': 1, 'time': datetime.now().isoformat()}
    else:
        session[key]['count'] += 1
        session[key]['time'] = datetime.now().isoformat()
    
    session.modified = True

def limpiar_intentos_fallidos(email):
    """Limpia los intentos fallidos después de un login exitoso"""
    key = f'login_fails_{email}'
    if key in session:
        session.pop(key, None)

def enviar_email_recuperacion(usuario):
    """Envía email de recuperación de contraseña (o simula en desarrollo)"""
    try:
        token = usuario.generar_token_recuperacion()
        db.session.commit()
        
        reset_url = url_for('auth.reset_password', token=token, _external=True)
        
        # EN DESARROLLO: Mostrar el enlace en consola
        print("\n" + "="*80)
        print(f"ENLACE DE RECUPERACIÓN (Desarrollo):")
        print(f"Para: {usuario.email}")
        print(f"Enlace: {reset_url}")
        print("="*80 + "\n")
        
        # Solo enviar email si está configurado y no estamos en modo supresión
        from flask import current_app
        if not current_app.config.get('MAIL_SUPPRESS_SEND', True):
            msg = Message(
                subject="Recuperación de Contraseña - SaaS Marketplace",
                sender=current_app.config.get('MAIL_DEFAULT_SENDER', 'noreply@saas-marketplace.com'),
                recipients=[usuario.email]
            )
            
            msg.body = f"""
            Hola {usuario.nombre_completo if hasattr(usuario, 'nombre_completo') else usuario.nombre},
            
            Has solicitado restablecer tu contraseña. Para hacerlo, haz clic en el siguiente enlace:
            
            {reset_url}
            
            Este enlace expirará en 24 horas.
            
            Si no solicitaste este cambio, ignora este mensaje.
            
            Saludos,
            El equipo de SaaS Marketplace
            """
            
            mail.send(msg)
            return True
        else:
            # En desarrollo, consideramos que el email fue "enviado"
            return True
            
    except Exception as e:
        print(f"Error en recuperación de contraseña: {e}")
        # En desarrollo, aún devolvemos True para que el flujo continúe
        return True
# ============================================
# RUTAS DE AUTENTICACIÓN
# ============================================

# --- LOGIN UNIFICADO ---
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if getattr(current_user, 'tipo_usuario', '') == 'interno':
            return redirect(url_for('tenant.dashboard'))
        return redirect(url_for('store.home'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        
        # Validar campos vacíos
        if not email or not password:
            flash('Por favor ingresa correo y contraseña', 'warning')
            return render_template('auth/login.html')
        
        # Verificar intentos fallidos
        puede_intentar, mensaje = verificar_intentos_fallidos(email)
        if not puede_intentar:
            flash(mensaje, 'danger')
            return render_template('auth/login.html')
        
        # Buscar usuario
        user = Usuario.query.filter_by(email=email).first()
        es_cliente = False
        
        if not user:
            user = ClienteFinal.query.filter_by(email=email).first()
            es_cliente = True
        
        # Verificar si el usuario existe
        if not user:
            registrar_intento_fallido(email)
            flash('Credenciales incorrectas', 'danger')
            return render_template('auth/login.html')
        
        # Verificar si el usuario está bloqueado
        if user.esta_bloqueado():
            flash('Tu cuenta está temporalmente bloqueada. Intenta nuevamente en 15 minutos.', 'danger')
            return render_template('auth/login.html')
        
        # Verificar contraseña
        if user.verificar_password(password):
            # Login exitoso
            limpiar_intentos_fallidos(email)
            user.reiniciar_intentos_fallidos()
            user.ultimo_login = datetime.utcnow()
            db.session.commit()
            
            login_user(user, remember=True)
            
            # Redirección inteligente
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            
            if es_cliente:
                return redirect(url_for('store.home'))
            else:
                if user.rol and user.rol.nombre == 'Superusuario':
                    return redirect(url_for('superadmin.dashboard'))
                else:
                    return redirect(url_for('tenant.dashboard'))
        else:
            # Contraseña incorrecta
            registrar_intento_fallido(email)
            user.incrementar_intento_fallido()
            db.session.commit()
            
            if user.esta_bloqueado():
                flash('Demasiados intentos fallidos. Tu cuenta ha sido bloqueada por 15 minutos.', 'danger')
            else:
                flash('Credenciales incorrectas', 'danger')
            
            return render_template('auth/login.html')

    return render_template('auth/login.html')

# --- REGISTRO EMPRESA ---
@auth_bp.route('/registro-empresa', methods=['GET', 'POST'])
def registro_empresa():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))

    planes_disponibles = Plan.query.order_by(Plan.precio_mensual).all()

    if request.method == 'POST':
        nombre_empresa = request.form.get('nombre_empresa')
        slug = request.form.get('slug')
        plan_seleccionado_id = request.form.get('plan_id')
        
        nombre_usuario = request.form.get('nombre_usuario')
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        
        # Validaciones básicas
        if not all([nombre_empresa, slug, plan_seleccionado_id, nombre_usuario, email, password]):
            flash('Por favor completa todos los campos obligatorios', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)
        
        # Validar fortaleza de contraseña
        es_valida, errores = validar_fortaleza_contrasena(password)
        if not es_valida:
            for error in errores:
                flash(error, 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)
        
        if not plan_seleccionado_id:
            flash('Por favor selecciona un plan de suscripción.', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)

        if Empresa.query.filter_by(subdominio_o_slug=slug).first():
            flash('Ese nombre de URL (slug) ya está ocupado', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)
            
        if Usuario.query.filter_by(email=email).first():
            flash('Ese correo ya está registrado', 'warning')
            return render_template('auth/register.html', planes=planes_disponibles)

        # Crear Empresa
        nueva_empresa = Empresa(
            nombre_comercial=nombre_empresa, 
            subdominio_o_slug=slug,
            plan_id=int(plan_seleccionado_id)
        )
        db.session.add(nueva_empresa)
        db.session.commit()
        
        # Crear Rol Administrador si no existe
        rol_admin = Rol.query.filter_by(nombre='Administrador').first()
        if not rol_admin:
            rol_admin = Rol(nombre='Administrador')
            db.session.add(rol_admin)
            db.session.commit()

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        nuevo_usuario = Usuario(
            empresa_id=nueva_empresa.id,
            rol_id=rol_admin.id,
            nombre_completo=nombre_usuario,
            email=email,
            password_hash=hashed_password,
            token_verificacion=secrets.token_urlsafe(32)
        )
        db.session.add(nuevo_usuario)
        
        # Categoría por defecto
        cat_default = Categoria(empresa_id=nueva_empresa.id, nombre="General")
        db.session.add(cat_default)
        
        db.session.commit()
        
        flash('Tienda creada exitosamente. ¡Bienvenido!', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html', planes=planes_disponibles)

# --- REGISTRO CLIENTE FINAL ---
@auth_bp.route('/registro-cliente', methods=['GET', 'POST'])
def registro_cliente():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))

    if request.method == 'POST':
        nombre = request.form.get('nombre')
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        
        # Validaciones
        if not all([nombre, email, password]):
            flash('Por favor completa todos los campos', 'warning')
            return redirect(url_for('auth.registro_cliente'))
        
        # Validar fortaleza de contraseña
        es_valida, errores = validar_fortaleza_contrasena(password)
        if not es_valida:
            for error in errores:
                flash(error, 'warning')
            return redirect(url_for('auth.registro_cliente'))
        
        # Validar si ya existe
        if ClienteFinal.query.filter_by(email=email).first() or Usuario.query.filter_by(email=email).first():
            flash('Este correo ya está registrado', 'warning')
            return redirect(url_for('auth.registro_cliente'))

        # Crear Cliente
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        nuevo_cliente = ClienteFinal(
            nombre=nombre,
            email=email,
            password_hash=hashed_password,
            es_generico=False
        )
        db.session.add(nuevo_cliente)
        db.session.commit()
        
        flash('Cuenta creada. ¡Bienvenido a nuestro Marketplace!', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register_client.html')

# --- RECUPERACIÓN DE CONTRASEÑA ---
@auth_bp.route('/recuperar-password', methods=['GET', 'POST'])
def recuperar_password():
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        
        if not email:
            flash('Por favor ingresa tu correo electrónico', 'warning')
            return render_template('auth/recuperar_password.html')
        
        # Buscar usuario (tanto interno como cliente)
        user = Usuario.query.filter_by(email=email).first() or \
               ClienteFinal.query.filter_by(email=email).first()
        
        if user:
            # Generar y enviar token
            if enviar_email_recuperacion(user):
                flash('Se ha enviado un enlace de recuperación a tu correo. Revisa tu bandeja de entrada.', 'info')
            else:
                flash('Hubo un error al enviar el email. Por favor, contacta al soporte.', 'danger')
        else:
            flash('No se encontró una cuenta con ese email.', 'warning')
        
        return render_template('auth/recuperar_password.html')
    
    return render_template('auth/recuperar_password.html')

@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for('store.home'))
    
    # Buscar usuario con token válido
    user = Usuario.query.filter_by(token_recuperacion=token).first() or \
           ClienteFinal.query.filter_by(token_recuperacion=token).first()
    
    if not user or not user.verificar_token_recuperacion(token):
        flash('El enlace de recuperación es inválido o ha expirado', 'danger')
        return redirect(url_for('auth.login'))
    
    if request.method == 'POST':
        nueva_password = request.form.get('password')
        confirmar = request.form.get('confirm_password')
        
        if nueva_password != confirmar:
            flash('Las contraseñas no coinciden', 'danger')
            return render_template('auth/reset_password.html', token=token)
        
        # Validar fortaleza
        es_valida, errores = validar_fortaleza_contrasena(nueva_password)
        if not es_valida:
            for error in errores:
                flash(error, 'warning')
            return render_template('auth/reset_password.html', token=token)
        
        # Actualizar contraseña
        user.actualizar_password(nueva_password)
        user.token_recuperacion = None
        user.token_expira = None
        user.reiniciar_intentos_fallidos()
        db.session.commit()
        
        flash('Contraseña actualizada exitosamente. Ya puedes iniciar sesión.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/reset_password.html', token=token)

# --- CAMBIO DE CONTRASEÑA (para usuarios logueados) ---
@auth_bp.route('/cambiar-password', methods=['GET', 'POST'])
@login_required
def cambiar_password():
    if request.method == 'POST':
        current_password = request.form.get('current_password')
        nueva_password = request.form.get('new_password')
        confirmar_password = request.form.get('confirm_password')
        
        # Verificar contraseña actual
        if not current_user.verificar_password(current_password):
            flash('La contraseña actual es incorrecta', 'danger')
            return redirect(url_for('tenant.settings'))
        
        # Validar que las nuevas contraseñas coincidan
        if nueva_password != confirmar_password:
            flash('Las nuevas contraseñas no coinciden', 'danger')
            return redirect(url_for('tenant.settings'))
        
        # Validar fortaleza
        es_valida, errores = validar_fortaleza_contrasena(nueva_password)
        if not es_valida:
            for error in errores:
                flash(error, 'warning')
            return redirect(url_for('tenant.settings'))
        
        # Actualizar contraseña
        current_user.actualizar_password(nueva_password)
        db.session.commit()
        
        flash('Contraseña actualizada exitosamente', 'success')
        return redirect(url_for('tenant.settings'))
    
    return redirect(url_for('tenant.settings'))

# --- LOGOUT ---
@auth_bp.route('/logout')
def logout():
    logout_user()
    flash('Has cerrado sesión exitosamente', 'info')
    return redirect(url_for('store.home'))

# --- VERIFICACIÓN DE EMAIL ---
@auth_bp.route('/verificar-email/<token>')
def verificar_email(token):
    if current_user.is_authenticated:
        user = current_user
    else:
        user = Usuario.query.filter_by(token_verificacion=token).first() or \
               ClienteFinal.query.filter_by(token_verificacion=token).first()
    
    if user and hasattr(user, 'token_verificacion') and user.token_verificacion == token:
        user.email_verificado = True
        user.token_verificacion = None
        db.session.commit()
        
        if current_user.is_authenticated:
            flash('¡Email verificado exitosamente!', 'success')
            if getattr(current_user, 'tipo_usuario', '') == 'interno':
                return redirect(url_for('tenant.dashboard'))
            return redirect(url_for('store.home'))
        else:
            flash('¡Email verificado exitosamente! Ahora puedes iniciar sesión.', 'success')
            return redirect(url_for('auth.login'))
    
    flash('Token de verificación inválido o expirado', 'danger')
    return redirect(url_for('store.home'))