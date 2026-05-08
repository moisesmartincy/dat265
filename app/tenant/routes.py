from flask import render_template
from flask_login import login_required, current_user
from app.tenant import tenant_bp

@tenant_bp.route('/dashboard')
@login_required
def dashboard():
    # Renderizamos la plantilla bonita en lugar de texto plano
    return render_template('tenant/dashboard.html')

from flask import render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user, logout_user
from app import db, bcrypt
from app.tenant import tenant_bp
from app.models import Empresa, Usuario # Asegúrate de importar tus modelos

# Ruta principal para ver la página de ajustes
@tenant_bp.route('/ajustes')
@login_required
def settings():
    return render_template('tenant/settings.html')

# 1. ACTUALIZAR PERFIL
@tenant_bp.route('/ajustes/perfil', methods=['POST'])
@login_required
def update_profile():
    nombre = request.form.get('nombre')
    email = request.form.get('email')
    
    # Validar que el email no lo use otro usuario (si lo cambió)
    if email != current_user.email:
        user_exist = Usuario.query.filter_by(email=email).first()
        if user_exist:
            flash('Ese correo ya está en uso por otro usuario.', 'danger')
            return redirect(url_for('tenant.settings'))
    
    current_user.nombre_completo = nombre
    current_user.email = email
    db.session.commit()
    
    flash('Perfil actualizado correctamente.', 'success')
    return redirect(url_for('tenant.settings'))

# 2. CAMBIAR CONTRASEÑA
@tenant_bp.route('/ajustes/password', methods=['POST'])
@login_required
def change_password():
    current_pass = request.form.get('current_password')
    new_pass = request.form.get('new_password')
    
    # Verificar que la contraseña actual sea correcta
    if not bcrypt.check_password_hash(current_user.password_hash, current_pass):
        flash('La contraseña actual es incorrecta.', 'danger')
        return redirect(url_for('tenant.settings'))
    
    # Encriptar y guardar la nueva
    hashed_password = bcrypt.generate_password_hash(new_pass).decode('utf-8')
    current_user.password_hash = hashed_password
    db.session.commit()
    
    flash('Contraseña cambiada con éxito.', 'success')
    return redirect(url_for('tenant.settings'))

# 3. ELIMINAR EMPRESA
@tenant_bp.route('/ajustes/eliminar-empresa', methods=['POST'])
@login_required
def delete_company():
    confirmacion = request.form.get('confirmacion')
    
    if confirmacion != 'ELIMINAR':
        flash('Confirmación incorrecta. La empresa no fue eliminada.', 'warning')
        return redirect(url_for('tenant.settings'))
    
    # Obtener la empresa del usuario actual
    empresa = Empresa.query.get(current_user.empresa_id)
    
    if empresa:
        try:
            # Al eliminar la empresa, el "cascade" en la DB debería borrar usuarios y productos
            # Pero para seguridad en SQLAlchemy, borramos el objeto empresa directamente
            db.session.delete(empresa)
            db.session.commit()
            
            # Cerrar sesión forzosamente
            logout_user()
            flash('Tu empresa y todos sus datos han sido eliminados permanentemente.', 'info')
            return redirect(url_for('store.home'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al eliminar la empresa: {str(e)}', 'danger')
            return redirect(url_for('tenant.settings'))
            
    return redirect(url_for('store.home'))