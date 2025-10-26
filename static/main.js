function toggleCfg(sel){
  document.querySelectorAll('.cfg').forEach(el=>el.classList.add('hidden'));
  const cls = '.cfg-' + sel.value;
  document.querySelectorAll(cls).forEach(el=>el.classList.remove('hidden'));
}
