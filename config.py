import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Clave secreta
    SECRET_KEY = os.environ.get('SECRET_KEY') or os.urandom(32).hex()
    
    # Conexión a PostgreSQL
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'postgresql://postgres:123@localhost:5432/saas_taller'
    
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Configuraciones de subida de archivos
    UPLOAD_FOLDER = os.path.join(os.getcwd(), 'app/static/uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    
    # Configuración de email (PARA DESARROLLO - DESACTIVA ENVÍO REAL)
    MAIL_SERVER = 'smtp.gmail.com'
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USE_SSL = False
    MAIL_USERNAME = None  # No configurar en desarrollo
    MAIL_PASSWORD = None  # No configurar en desarrollo
    MAIL_DEFAULT_SENDER = 'noreply@saas-marketplace.com'
    MAIL_SUPPRESS_SEND = True  # IMPORTANTE: No enviar emails realmente