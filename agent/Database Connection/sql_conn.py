import mysql.connector 
import os
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USERNAME"),
        password=os.getenv("DB_PASS"),
        database=os.getenv("DB_NAME"),
        force_ipv6=False
    )

if __name__ == "__main__":
    connection = get_connection()

    print("Connected:", connection.is_connected())
    connection.close()