import shutil
def backup_database(source_path,destination_path):
    shutil.copyfile(source_path,destination_path)
