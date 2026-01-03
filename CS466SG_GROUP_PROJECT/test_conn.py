import pyodbc
from mysql.connector import connect, Error
from mysql.connector import errorcode as mysql_error

def get_mysql_connection(host, port, user, password, database):
    try:
        conn = connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database
        )
        print("Kết nối MySQL thành công!")
        return conn
    except Error as e:
        print(f"Kết nối MySQL thất bại: {e}")
        return None
if __name__ == "__main__":
    # Thông tin kết nối MySQL
    mysql_info = {
        "host": "127.0.0.1",
        "port": 3306,
        "user": "root",
        "password": "123456",
        "database": "myweb"
    }
    
    mysql_conn = get_mysql_connection(**mysql_info)
    if mysql_conn:
        mysql_conn.close()