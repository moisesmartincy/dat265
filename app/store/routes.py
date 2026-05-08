from flask import render_template
from app.store import store_bp
from app.models import Producto, Categoria
from flask_login import current_user

@store_bp.route('/')
def home():
    try:
        # Obtener productos (filtramos solo los activos)
        productos = Producto.query.filter_by(activo=True).all()
        
        # Obtener categorías para el sidebar
        categorias = Categoria.query.filter_by(activo=True).limit(10).all()
        
        return render_template('store/index.html', 
                             productos=productos, 
                             categorias=categorias)
    except Exception as e:
        print(f"Error en store home: {e}")
        # Si hay error, devolver lista vacía
        return render_template('store/index.html', 
                             productos=[], 
                             categorias=[])