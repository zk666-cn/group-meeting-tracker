"""Identity checks for named local simulation windows only."""
from flask import current_app


def matches_window(user):
    identity = current_app.config.get('SIMULATION_IDENTITY')
    if not identity:
        return True
    if identity in {'primary', 'assistant'}:
        return user['role'] == 'teacher' and user['mentor_type'] == identity
    if identity == 'doctoral':
        return user['role'] == 'student' and user['study_level'] == '博士'
    return user['role'] == 'student' and user['study_level'] != '博士'


def mismatch_message():
    label = current_app.config['SIMULATION_INFO']['channel']
    return f'当前是{label}，账号身份不匹配，请使用对应身份的账号登录。其他窗口的登录不受影响。'
