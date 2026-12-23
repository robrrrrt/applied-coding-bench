import json
def select_server_pid(owners,health_body):
    try:
        data=json.loads(health_body)
        if data.get('status') in ('healthy','loading') and owners:return owners[0]
    except (ValueError,TypeError,AttributeError):pass
    return None
