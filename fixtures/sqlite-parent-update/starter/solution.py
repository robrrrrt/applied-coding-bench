def save_parent(connection,id,name):
    connection.execute('INSERT OR REPLACE INTO parent(id,name) VALUES(?,?)',(id,name))
