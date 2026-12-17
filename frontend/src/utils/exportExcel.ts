import ExcelJS from 'exceljs'

// 统一样式常量
const THEME = {
  titleFont: { bold: true, size: 13, color: { argb: 'FFFFFFFF' } },
  titleFill: { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF1F4E79' } }, // 深蓝
  headerFont: { bold: true, size: 11, color: { argb: 'FF1F4E79' } },
  headerFill: { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFDDEBF7' } }, // 浅蓝
  border: {
    top: { style: 'thin', color: { argb: 'FFB0B0B0' } },
    left: { style: 'thin', color: { argb: 'FFB0B0B0' } },
    bottom: { style: 'thin', color: { argb: 'FFB0B0B0' } },
    right: { style: 'thin', color: { argb: 'FFB0B0B0' } }
  },
  criticalFont: { bold: true, color: { argb: 'FFC00000' } } // 关键尺寸红色加粗
}

/** 写一个带样式的表格区块：节标题 + 表头 + 数据行，返回下一可用行号 */
function writeSection(
  sheet: ExcelJS.Worksheet,
  startRow: number,
  title: string,
  headers: string[],
  rows: (string | number | null)[][],
  criticalCol?: number // 从1开始，该列非空则整行标红加粗
): number {
  // 节标题（合并单元格）
  const titleRow = sheet.getRow(startRow)
  titleRow.getCell(1).value = title
  titleRow.getCell(1).font = THEME.titleFont
  titleRow.getCell(1).fill = THEME.titleFill
  titleRow.height = 22
  sheet.mergeCells(startRow, 1, startRow, Math.max(headers.length, 1))

  // 表头
  const headerRow = sheet.getRow(startRow + 1)
  headers.forEach((h, i) => {
    const cell = headerRow.getCell(i + 1)
    cell.value = h
    cell.font = THEME.headerFont
    cell.fill = THEME.headerFill
    cell.border = THEME.border
    cell.alignment = { vertical: 'middle', horizontal: 'center', wrapText: true }
  })
  headerRow.height = 20

  // 数据行
  rows.forEach((r, ri) => {
    const row = sheet.getRow(startRow + 2 + ri)
    const isCritical = criticalCol != null && !!r[criticalCol - 1]
    r.forEach((v, ci) => {
      const cell = row.getCell(ci + 1)
      cell.value = (v === null || v === undefined) ? '—' : v
      cell.border = THEME.border
      if (isCritical) cell.font = THEME.criticalFont
      // 长文本列自动换行 + 顶端对齐
      if (typeof v === 'string' && v.length > 20) {
        cell.alignment = { vertical: 'top', wrapText: true }
      }
    })
  })
  return startRow + 2 + rows.length + 1 // 空一行
}

/** 导出提取结果为带样式的 xlsx */
export async function exportExtractionExcel(
  data: any,
  filename = `extraction-table-${Date.now()}.xlsx`
) {
  const wb = new ExcelJS.Workbook()
  const sheet = wb.addWorksheet('提取结果', {
    views: [{ state: 'frozen', ySplit: 0 }],
    properties: { defaultRowHeight: 18 }
  })

  // 顶部标题：文件名 + 导出时间
  const meta = data?.metadata || {}
  let row = 1
  const infoRow = sheet.getRow(row)
  infoRow.getCell(1).value = `工程图纸信息提取结果${meta.filename ? ' — ' + meta.filename : ''}`
  infoRow.getCell(1).font = { bold: true, size: 15, color: { argb: 'FF1F4E79' } }
  infoRow.height = 26
  infoRow.getCell(3).value = `导出时间：${new Date().toLocaleString('zh-CN')}`
  infoRow.getCell(3).font = { size: 10, color: { argb: 'FF808080' } }
  row += 2

  // 元数据
  const metaRows = Object.entries(meta)
    .filter(([k, v]) => k !== 'pages' && typeof v !== 'object')
    .map(([k, v]) => [k, String(v)])
  if (metaRows.length) {
    row = writeSection(sheet, row, '元数据', ['项目', '值'], metaRows)
  }

  // 尺寸信息
  const dimRows = data?.dimensions?.rows || []
  if (dimRows.length) {
    row = writeSection(
      sheet,
      row,
      '尺寸信息',
      ['序号', '尺寸值', '单位', '类型', '上公差', '下公差', '关键尺寸', '原文', '描述'],
      dimRows.map((r: any) => [
        r.序号 ?? '',
        `${r.尺寸标准?.symbol || ''}${r.尺寸标准?.value ?? ''}`,
        r.尺寸标准?.unit || '—',
        r.尺寸标准?.type || '—',
        r.上公差 ?? '—',
        r.下公差 ?? '—',
        r.is_critical ? '★' : '',
        r.原文 || '—',
        r.描述 || '—'
      ]),
      7 // 关键尺寸列
    )
  }

  // 材料与镀层
  const mc = data?.material_coating
  if (mc) {
    const matRows: (string | number | null)[][] = []
    const coating = mc.镀层
    const material = mc.材料
    if (coating) {
      matRows.push(['镀层类型', coating.type ?? '—'])
      if (coating.thickness) {
        matRows.push(['镀层厚度', `${coating.thickness.min ?? '?'}~${coating.thickness.max ?? '?'} ${coating.thickness.unit || ''}`.trim()])
      }
    }
    if (material) {
      matRows.push(['材料牌号', material.grade ?? '—'])
      if (material.Br) {
        matRows.push(['剩磁Br', `${material.Br.min ?? '?'}~${material.Br.max ?? '?'} ${material.Br.unit || ''}`.trim()])
      }
    }
    // 其余键值原样带出，避免遗漏
    Object.entries(mc).forEach(([k, v]) => {
      if (k === '镀层' || k === '材料') return
      if (v !== null && typeof v !== 'object') matRows.push([k, String(v)])
    })
    if (matRows.length) {
      row = writeSection(sheet, row, '材料与镀层', ['项目', '值'], matRows)
    }
  }

  // 技术要求
  const reqs = data?.technical_requirements || []
  if (reqs.length) {
    row = writeSection(
      sheet,
      row,
      '技术要求',
      ['序号', '类别', '内容'],
      reqs.map((r: any) => [r.序号 ?? '', r.类别 ?? '', r.内容 ?? ''])
    )
  }

  // 列宽
  sheet.columns = [
    { width: 10 }, { width: 14 }, { width: 8 }, { width: 12 },
    { width: 10 }, { width: 10 }, { width: 10 }, { width: 24 }, { width: 40 }
  ]

  const buffer = await wb.xlsx.writeBuffer()
  const blob = new Blob([buffer], {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
