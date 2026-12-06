import os

from sqlalchemy import URL, create_engine, text

from app.models import Base


url = URL.create(
    drivername="postgresql+pg8000",
    username="postgres",
    password=os.environ["DB_PASSWORD"],
    host="localhost",
    port=5433,
    database="order_inventory",
)

engine = create_engine(url)


def check_connection():
    Base.metadata.create_all(engine)

    with engine.connect() as connection:
        database, port = connection.execute(
            text("SELECT current_database(), inet_server_port()")
        ).one()
        print(f"Connected to {database} on port {port}")

if __name__ == "__main__":
    check_connection()