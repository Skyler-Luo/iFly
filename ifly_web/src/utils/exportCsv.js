function cell(value) {
  let text = String(value ?? '')
  // 用户输入可能会被电子表格当作公式执行。
  if (typeof value === 'string' && /^\s*[=+\-@]/.test(text)) text = "'" + text
  return '"' + text.replace(/"/g, '""') + '"'
}

export function exportCsv(filename, headers, rows) {
  const csv = [headers, ...rows].map(row => row.map(cell).join(',')).join('\r\n')
  const blob = new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' })
  downloadCsv(filename, blob)
}

export function downloadCsv(filename, blob) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename + '.csv'
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
