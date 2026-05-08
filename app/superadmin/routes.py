from functools import wraps
from flask import render_template, redirect, url_for, flash, abort, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.superadmin import superadmin_bp
from app.models import Empresa, Usuario, ClienteFinal, Plan, Producto, Categoria
from sqlalchemy import or_
import uuid
from datetime import datetime

# --- DECORADOR DE SEGURIDAD PERSONALIZADO ---
def superadmin_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if getattr(current_user, 'tipo_usuario', '') == 'cliente' or \
           current_user.rol.nombre != 'Superusuario':
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

# --- RUTA DASHBOARD PRINCIPAL CON FILTROS ---
@superadmin_bp.route('/dashboard')
@superadmin_required
def dashboard():
    # Obtener parámetros de filtro de la URL
    buscar = request.args.get('buscar', '', type=str)
    estado = request.args.get('estado', '', type=str)
    plan_id = request.args.get('plan_id', '', type=str)
    orden = request.args.get('orden', 'reciente', type=str)
    pagina = request.args.get('pagina', 1, type=int)
    por_pagina = 10

    # Construir consulta base
    consulta = Empresa.query.filter(Empresa.subdominio_o_slug != 'admin-system')

    # Aplicar filtro de búsqueda
    if buscar:
        consulta = consulta.filter(
            or_(
                Empresa.nombre_comercial.ilike(f'%{buscar}%'),
                Empresa.subdominio_o_slug.ilike(f'%{buscar}%'),
                Empresa.razon_social.ilike(f'%{buscar}%')
            )
        )
    
    # Aplicar filtro de estado
    if estado:
        consulta = consulta.filter(Empresa.esta_activa == (estado == 'activa'))
    
    # Aplicar filtro de plan
    if plan_id and plan_id.isdigit():
        consulta = consulta.filter(Empresa.plan_id == int(plan_id))
    
    # Aplicar orden
    if orden == 'nombre':
        consulta = consulta.order_by(Empresa.nombre_comercial.asc())
    elif orden == 'antiguo':
        consulta = consulta.order_by(Empresa.fecha_creacion.asc())
    else:
        consulta = consulta.order_by(Empresa.fecha_creacion.desc())

    # Paginación
    empresas_paginadas = consulta.paginate(
        page=pagina, per_page=por_pagina, error_out=False
    )

    # Estadísticas Generales
    total_empresas = Empresa.query.filter(Empresa.subdominio_o_slug != 'admin-system').count()
    total_usuarios_internos = Usuario.query.count() - 1
    total_clientes = ClienteFinal.query.count()
    
    # Estadísticas filtradas
    empresas_filtradas = consulta.count()
    
    # Obtener todos los planes para el filtro
    planes = Plan.query.all()

    return render_template('superadmin/dashboard.html', 
                           empresas=empresas_paginadas,
                           planes=planes,
                           stats={
                               'empresas': total_empresas,
                               'usuarios': total_usuarios_internos,
                               'clientes': total_clientes,
                               'filtradas': empresas_filtradas
                           },
                           filtros={
                               'buscar': buscar,
                               'estado': estado,
                               'plan_id': plan_id,
                               'orden': orden
                           })

# --- CRUD: CREAR NUEVA EMPRESA ---
@superadmin_bp.route('/empresa/nueva', methods=['GET', 'POST'])
@superadmin_required
def crear_empresa():
    planes = Plan.query.all()
    
    if request.method == 'POST':
        try:
            # Obtener datos del formulario
            nombre_comercial = request.form.get('nombre_comercial')
            subdominio_slug = request.form.get('subdominio_slug')
            razon_social = request.form.get('razon_social')
            identificador_fiscal = request.form.get('identificador_fiscal')
            plan_id = request.form.get('plan_id')
            moneda = request.form.get('moneda', 'USD')
            impuesto = request.form.get('impuesto', 0.0)
            
            # Validaciones
            if not nombre_comercial or not subdominio_slug or not plan_id:
                flash('Los campos nombre, slug y plan son obligatorios', 'danger')
                return render_template('superadmin/crear_empresa.html', planes=planes)
            
            # Verificar slug único
            if Empresa.query.filter_by(subdominio_o_slug=subdominio_slug).first():
                flash('El slug/subdominio ya está en uso', 'danger')
                return render_template('superadmin/crear_empresa.html', planes=planes)
            
            # Verificar identificador fiscal único si se proporcionó
            if identificador_fiscal and Empresa.query.filter_by(identificador_fiscal=identificador_fiscal).first():
                flash('El identificador fiscal ya está registrado', 'danger')
                return render_template('superadmin/crear_empresa.html', planes=planes)
            
            # Crear nueva empresa
            nueva_empresa = Empresa(
                nombre_comercial=nombre_comercial,
                subdominio_o_slug=subdominio_slug,
                razon_social=razon_social or None,
                identificador_fiscal=identificador_fiscal or None,
                plan_id=int(plan_id),
                moneda_pref=moneda,
                porcentaje_impuesto=float(impuesto) if impuesto else 0.0,
                esta_activa=True
            )
            
            db.session.add(nueva_empresa)
            db.session.commit()
            
            # Crear categoría por defecto
            categoria_default = Categoria(
                empresa_id=nueva_empresa.id,
                nombre="General",
                activo=True
            )
            db.session.add(categoria_default)
            db.session.commit()
            
            flash(f'Empresa "{nombre_comercial}" creada exitosamente', 'success')
            return redirect(url_for('superadmin.dashboard'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al crear la empresa: {str(e)}', 'danger')
    
    return render_template('superadmin/crear_empresa.html', planes=planes)

# --- CRUD: VER DETALLES DE EMPRESA ---
# --- RUTA PARA VER DETALLES DE EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>')
@superadmin_required
def ver_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    # Obtener estadísticas de la empresa - CORRECCIÓN AQUÍ
    usuarios_empresa = Usuario.query.filter_by(empresa_id=empresa.id).count()
    productos_empresa = len(empresa.productos)  # Cambiar .count() por len()
    categorias_empresa = len(empresa.categorias)  # Cambiar .count() por len()
    
    # Obtener todos los planes para el selector
    planes = Plan.query.all()
    
    # Obtener productos recientes
    productos_recientes = Producto.query.filter_by(empresa_id=empresa.id).order_by(
        Producto.id.desc()
    ).limit(5).all()
    
    # Obtener usuarios de la empresa
    usuarios = Usuario.query.filter_by(empresa_id=empresa.id).all()
    
    return render_template('superadmin/detalle_empresa.html',
                          empresa=empresa,
                          planes=planes,
                          productos=productos_recientes,
                          usuarios=usuarios,
                          stats={
                              'usuarios': usuarios_empresa,
                              'productos': productos_empresa,
                              'categorias': categorias_empresa
                          })

# --- CRUD: ACTUALIZAR EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/editar', methods=['GET', 'POST'])
@superadmin_required
def editar_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    planes = Plan.query.all()
    
    if empresa.subdominio_o_slug == 'admin-system':
        flash('No puedes editar la empresa del sistema.', 'danger')
        return redirect(url_for('superadmin.dashboard'))
    
    if request.method == 'POST':
        try:
            # Obtener datos del formulario
            empresa.nombre_comercial = request.form.get('nombre_comercial')
            nueva_slug = request.form.get('subdominio_slug')
            
            # Validar slug único si cambió
            if nueva_slug != empresa.subdominio_o_slug:
                if Empresa.query.filter_by(subdominio_o_slug=nueva_slug).first():
                    flash('El nuevo slug ya está en uso', 'danger')
                    return redirect(url_for('superadmin.editar_empresa', empresa_id=empresa.id))
                empresa.subdominio_o_slug = nueva_slug
            
            empresa.razon_social = request.form.get('razon_social') or None
            empresa.identificador_fiscal = request.form.get('identificador_fiscal') or None
            empresa.plan_id = int(request.form.get('plan_id'))
            empresa.moneda_pref = request.form.get('moneda', 'USD')
            empresa.porcentaje_impuesto = float(request.form.get('impuesto', 0.0))
            
            # Verificar estado
            esta_activa = request.form.get('esta_activa')
            empresa.esta_activa = True if esta_activa == 'on' else False
            
            db.session.commit()
            flash('Empresa actualizada exitosamente', 'success')
            return redirect(url_for('superadmin.ver_empresa', empresa_id=empresa.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al actualizar: {str(e)}', 'danger')
    
    return render_template('superadmin/editar_empresa.html', empresa=empresa, planes=planes)

# --- CRUD: ELIMINAR EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/eliminar', methods=['POST'])
@superadmin_required
def eliminar_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    if empresa.subdominio_o_slug == 'admin-system':
        flash('No puedes eliminar la empresa del sistema.', 'danger')
        return redirect(url_for('superadmin.dashboard'))
    
    try:
        # Guardar nombre para mensaje
        nombre_empresa = empresa.nombre_comercial
        
        # Eliminar empresa (las relaciones con cascade se eliminarán automáticamente)
        db.session.delete(empresa)
        db.session.commit()
        
        flash(f'Empresa "{nombre_empresa}" eliminada permanentemente', 'success')
        return redirect(url_for('superadmin.dashboard'))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error al eliminar la empresa: {str(e)}', 'danger')
        return redirect(url_for('superadmin.ver_empresa', empresa_id=empresa_id))

# --- CRUD: ACTUALIZAR RÁPIDO (AJAX) ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/actualizar-campo', methods=['POST'])
@superadmin_required
def actualizar_campo_empresa(empresa_id):
    try:
        empresa = Empresa.query.get_or_404(empresa_id)
        campo = request.form.get('campo')
        valor = request.form.get('valor')
        
        if campo == 'esta_activa':
            empresa.esta_activa = valor == 'true'
        elif campo == 'plan_id':
            empresa.plan_id = int(valor)
        elif campo == 'moneda_pref':
            empresa.moneda_pref = valor
        elif campo == 'porcentaje_impuesto':
            empresa.porcentaje_impuesto = float(valor)
        
        db.session.commit()
        return jsonify({'success': True, 'message': 'Campo actualizado'})
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

# --- GESTIÓN DE USUARIOS DE EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/usuarios')
@superadmin_required
def gestionar_usuarios(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    usuarios = Usuario.query.filter_by(empresa_id=empresa.id).all()
    
    return render_template('superadmin/gestion_usuarios.html',
                          empresa=empresa,
                          usuarios=usuarios)

# --- CREAR USUARIO PARA EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/usuarios/nuevo', methods=['GET', 'POST'])
@superadmin_required
def crear_usuario_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    if request.method == 'POST':
        try:
            nombre = request.form.get('nombre_completo')
            email = request.form.get('email')
            password = request.form.get('password')
            rol_id = request.form.get('rol_id', 2)  # Por defecto Administrador
            
            # Validar email único
            if Usuario.query.filter_by(email=email).first():
                flash('El email ya está registrado', 'danger')
                return redirect(url_for('superadmin.crear_usuario_empresa', empresa_id=empresa_id))
            
            from app import bcrypt
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            
            nuevo_usuario = Usuario(
                empresa_id=empresa.id,
                rol_id=rol_id,
                nombre_completo=nombre,
                email=email,
                password_hash=hashed_password,
                activo=True
            )
            
            db.session.add(nuevo_usuario)
            db.session.commit()
            
            flash('Usuario creado exitosamente', 'success')
            return redirect(url_for('superadmin.gestionar_usuarios', empresa_id=empresa_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al crear usuario: {str(e)}', 'danger')
    
    # Obtener roles disponibles
    from app.models import Rol
    roles = Rol.query.all()
    
    return render_template('superadmin/crear_usuario.html', empresa=empresa, roles=roles)

# --- CAMBIAR ESTADO EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/cambiar_estado')
@superadmin_required
def toggle_estado_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    
    if empresa.subdominio_o_slug == 'admin-system':
        flash('No puedes desactivar la empresa del sistema.', 'danger')
        return redirect(url_for('superadmin.dashboard'))
    
    empresa.esta_activa = not empresa.esta_activa
    db.session.commit()
    
    estado = "activada" if empresa.esta_activa else "desactivada"
    flash(f'La empresa {empresa.nombre_comercial} ha sido {estado}.', 'info')
    
    return redirect(request.referrer or url_for('superadmin.dashboard'))

# --- CAMBIAR PLAN EMPRESA ---
@superadmin_bp.route('/empresa/<uuid:empresa_id>/cambiar-plan', methods=['POST'])
@superadmin_required
def cambiar_plan_empresa(empresa_id):
    empresa = Empresa.query.get_or_404(empresa_id)
    nuevo_plan_id = request.form.get('plan_id')
    
    if not nuevo_plan_id:
        flash('Debes seleccionar un plan', 'danger')
        return redirect(request.referrer or url_for('superadmin.dashboard'))
    
    plan = Plan.query.get(nuevo_plan_id)
    if not plan:
        flash('Plan no válido', 'danger')
        return redirect(request.referrer or url_for('superadmin.dashboard'))
    
    empresa.plan_id = plan.id
    db.session.commit()
    
    flash(f'Plan cambiado a {plan.nombre} para {empresa.nombre_comercial}', 'success')
    return redirect(request.referrer or url_for('superadmin.dashboard'))