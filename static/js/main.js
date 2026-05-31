// ── 火焰纹章论坛 主 JS ──

// Toast 提示
function showToast(msg, type = 'info') {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.textContent = msg;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity .3s';
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

// 点赞
document.addEventListener('click', function(e) {
  const likeBtn = e.target.closest('[data-type][data-id]');
  if (!likeBtn) return;
  if (likeBtn.hasAttribute('onclick')) return;

  e.preventDefault();
  const type = likeBtn.dataset.type;
  const id = likeBtn.dataset.id;

  const formData = new FormData();
  formData.append('type', type);
  formData.append('id', id);

  fetch('/like', { method: 'POST', body: formData })
    .then(r => r.json())
    .then(data => {
      if (data.error) return;
      likeBtn.classList.toggle('liked', data.liked);
      const countEl = likeBtn.querySelector('.like-count');
      if (countEl) countEl.textContent = data.count;
      const iconEl = likeBtn.querySelector('.like-icon');
      if (iconEl) iconEl.textContent = data.liked ? '❤️' : '🤍';
      showToast(data.liked ? '已点赞！' : '已取消点赞');
    })
    .catch(() => showToast('操作失败，请重试'));
});

// 自动关闭 Flash 消息
document.querySelectorAll('.alert').forEach(el => {
  setTimeout(() => {
    el.style.transition = 'opacity .5s';
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 500);
  }, 4000);
});

// 文本域计数
document.querySelectorAll('textarea[maxlength]').forEach(ta => {
  const max = parseInt(ta.maxLength);
  const hint = ta.parentElement.querySelector('.form-hint');
  if (hint) {
    ta.addEventListener('input', () => {
      hint.textContent = `${ta.value.length} / ${max}`;
    });
  }
});

// 平滑滚动到锚点
document.querySelectorAll('a[href^="#"]').forEach(a => {
  a.addEventListener('click', e => {
    const target = document.querySelector(a.getAttribute('href'));
    if (target) {
      e.preventDefault();
      target.scrollIntoView({ behavior: 'smooth' });
    }
  });
});

// 代码块高亮（简单处理）
document.querySelectorAll('.post-content').forEach(el => {
  el.innerHTML = el.innerHTML
    .replace(/`([^`]+)`/g, '<code style="background:rgba(255,255,255,.08);padding:.1rem .3rem;border-radius:3px;font-family:monospace;font-size:.88em">$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>');
});

// 表格响应式
document.querySelectorAll('table').forEach(table => {
  if (!table.closest('.admin-table') && !table.closest('.admin-main')) {
    const wrapper = document.createElement('div');
    wrapper.style.overflowX = 'auto';
    table.parentNode.insertBefore(wrapper, table);
    wrapper.appendChild(table);
    table.style.width = '100%';
    table.style.borderCollapse = 'collapse';
  }
});
