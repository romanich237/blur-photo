// Configuration contains no credentials: the Python process reads .env itself.
const path = require('node:path');
module.exports = {
  apps: [{
    name: 'blur-photo',
    cwd: __dirname,
    script: 'bot.py',
    interpreter: path.join(__dirname, '.venv', 'bin', 'python'),
    instances: 1,
    autorestart: true,
    restart_delay: 5000,
    max_restarts: 10,
    time: true,
  }],
};
