def config_paths(environment,home):
    return [environment.get('XDG_CONFIG_HOME',home+'/.config')]+environment.get('XDG_CONFIG_DIRS','/etc/xdg').split(':')
