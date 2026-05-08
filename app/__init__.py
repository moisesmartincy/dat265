import os
import urllib.parse
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_mail import Mail
from config import Config

# 1. Inicializamos las extensiones
db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
mail = Mail()

# Configuración del login
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Por favor inicia sesión para acceder a esta página.'
login_manager.login_message_category = 'info'

def create_app(config_class=Config):
    # 2. Creamos la instancia de Flask
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Agregar filtro Jinja2 para manipular URLs (para eliminar filtros)
    @app.template_filter('remove_arg')
    def remove_arg_filter(url, arg_name):
        """Elimina un argumento específico de una URL"""
        parsed = urllib.parse.urlparse(url)
        query_dict = urllib.parse.parse_qs(parsed.query)
        
        if arg_name in query_dict:
            del query_dict[arg_name]
        
        new_query = urllib.parse.urlencode(query_dict, doseq=True)
        new_url = urllib.parse.urlunparse(parsed._replace(query=new_query))
        return new_url

    # 3. Iniciamos las extensiones con la app
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)

    # 4. Importar y Registrar Blueprints
    from app.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from app.store.routes import store_bp
    app.register_blueprint(store_bp)

    from app.tenant.routes import tenant_bp
    app.register_blueprint(tenant_bp, url_prefix='/empresa')

    from app.superadmin.routes import superadmin_bp
    app.register_blueprint(superadmin_bp, url_prefix='/admin')

    return app