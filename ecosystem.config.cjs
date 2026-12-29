// Конфигурация не содержит секретов: Python самостоятельно читает .env.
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
  }, {
    // Отдельный процесс проверяет GitHub, не прерывая работу бота.
    name: 'blur-photo-update',
    cwd: __dirname,
    script: 'update.py',
    args: '--watch',
    interpreter: path.join(__dirname, '.venv', 'bin', 'python'),
    instances: 1,
    autorestart: true,
    restart_delay: 10000,
    max_restarts: 10,
    time: true,
  }],
};
