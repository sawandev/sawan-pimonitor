// Roda antes da tela aparecer, para não piscar na cor errada.
try {
  const t = localStorage.getItem('tema');
  if (t === 'claro' || t === 'escuro') document.documentElement.dataset.tema = t;
} catch { /* sem armazenamento: segue o aparelho */ }
