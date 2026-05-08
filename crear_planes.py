from app import create_app, db
from app.models import Plan

app = create_app()

def cargar_planes():
    with app.app_context():
        # Limpiamos planes existentes para evitar duplicados (Opcional)
        # db.session.query(Plan).delete()
        
        planes_data = [
            {
                "id": 1, 
                "nombre": "Emprendedor", 
                "precio": 0.00, 
                "usuarios": 1, 
                "productos": 15,
                "reportes": False
            },
            {
                "id": 2, 
                "nombre": "Pyme Pro", 
                "precio": 19.99, 
                "usuarios": 5, 
                "productos": 100,
                "reportes": True
            },
            {
                "id": 3, 
                "nombre": "Corporativo", 
                "precio": 49.99, 
                "usuarios": 10, 
                "productos": 1000,
                "reportes": True
            }
        ]

        print("Creando planes...")
        for p in planes_data:
            # Verificamos si existe para no dar error
            plan_existente = Plan.query.get(p["id"])
            if not plan_existente:
                nuevo_plan = Plan(
                    id=p["id"],
                    nombre=p["nombre"],
                    precio_mensual=p["precio"],
                    limite_usuarios=p["usuarios"],
                    limite_productos=p["productos"],
                    permite_reportes_avanzados=p["reportes"]
                )
                db.session.add(nuevo_plan)
                print(f"Plan creado: {p['nombre']}")
            else:
                print(f"El plan {p['nombre']} ya existía.")

        db.session.commit()
        print("¡Planes cargados exitosamente!")

if __name__ == "__main__":
    cargar_planes()