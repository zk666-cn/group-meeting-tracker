from groupmeet import create_app

app = create_app()

if __name__ == '__main__':
    from groupmeet.db import init_db
    with app.app_context():
        init_db()
    from groupmeet.weekly import worker
    with worker(lambda: app):
        app.run(host='127.0.0.1', port=5000, debug=False)
