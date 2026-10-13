import os

os.chdir('c:/Users/subba/OneDrive/Desktop/uday/uh billing system billing/uh billing system pos')
os.environ['DATABASE_URL'] = 'sqlite:///./test_auth2.db'

import main
from fastapi.testclient import TestClient

client = TestClient(main.app)
mail = 'newuserauth2@example.com'

r = client.post(
    '/register',
    data={
        'username': 'authuser2',
        'email': mail,
        'full_name': 'Auth User',
        'password': 'pass123',
        'confirm_password': 'pass123',
    },
    follow_redirects=False,
)
print('REGISTER_STATUS', r.status_code)
print('REGISTER_LOCATION', r.headers.get('location'))
print(r.text[:250])

r2 = client.post(
    '/login',
    data={'email': mail, 'password': 'pass123'},
    follow_redirects=False,
)
print('LOGIN_STATUS', r2.status_code)
print('LOGIN_LOCATION', r2.headers.get('location'))
print(r2.text[:250])
