import app from './index.js';
const port = Number(process.env.PORT || 3001);
app.listen(port, '127.0.0.1', () => console.log(`API: http://127.0.0.1:${port}`));
