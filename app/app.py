import os

from flask import Flask, jsonify

app = Flask(__name__)


@app.get('/')
def index():
    return jsonify(service='demo-app', version=os.getenv('APP_VERSION', 'dev'))


@app.get('/health')
def health():
    if os.getenv('SMOKE_FAILURE') == 'true':
        return jsonify(status='unavailable'), 500
    return jsonify(status='ok')
