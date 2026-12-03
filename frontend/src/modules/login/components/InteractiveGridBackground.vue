<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

interface ActiveTile {
  col: number
  row: number
  color: string
  alpha: number
}

const canvasRef = ref<HTMLCanvasElement | null>(null)

const CELL_SIZE = 13
const FADE_SPEED = 0.045
const PALETTE = [
  '#1a7f37', // verde GitHub intenso
  '#2da44e', // verde medio vivo
  '#4ac26b', // verde brillante
  '#0969da', // azul intenso
  '#e16f24', // naranja intenso
  '#8250df', // morado intenso
]

const activeTiles = new Map<string, ActiveTile>()
let rafId: number | null = null
let lastCellKey = ''

function pickColor(): string {
  return PALETTE[Math.floor(Math.random() * PALETTE.length)]
}

function drawGridLines(ctx: CanvasRenderingContext2D, width: number, height: number) {
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)'
  ctx.lineWidth = 1
  ctx.beginPath()

  for (let x = 0; x <= width; x += CELL_SIZE) {
    ctx.moveTo(x + 0.5, 0)
    ctx.lineTo(x + 0.5, height)
  }
  for (let y = 0; y <= height; y += CELL_SIZE) {
    ctx.moveTo(0, y + 0.5)
    ctx.lineTo(width, y + 0.5)
  }
  ctx.stroke()
}

function renderFrame() {
  const canvas = canvasRef.value
  if (!canvas) {
    rafId = null
    return
  }
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    rafId = null
    return
  }

  const dpr = window.devicePixelRatio || 1
  const width = canvas.width / dpr
  const height = canvas.height / dpr

  ctx.clearRect(0, 0, width, height)
  drawGridLines(ctx, width, height)

  for (const [key, tile] of activeTiles) {
    ctx.save()
    ctx.globalAlpha = tile.alpha
    ctx.fillStyle = tile.color
    ctx.fillRect(
      tile.col * CELL_SIZE + 1,
      tile.row * CELL_SIZE + 1,
      CELL_SIZE - 1,
      CELL_SIZE - 1,
    )
    ctx.restore()

    tile.alpha -= FADE_SPEED
    if (tile.alpha <= 0) {
      activeTiles.delete(key)
    }
  }

  if (activeTiles.size > 0) {
    rafId = requestAnimationFrame(renderFrame)
  } else {
    rafId = null
  }
}

function ensureAnimating() {
  if (rafId === null) {
    rafId = requestAnimationFrame(renderFrame)
  }
}

function spawnTile(col: number, row: number, initialAlpha = 0.92) {
  const key = `${col},${row}`
  activeTiles.set(key, {
    col,
    row,
    color: pickColor(),
    alpha: initialAlpha,
  })
}

function handleMouseMove(e: MouseEvent) {
  const col = Math.floor(e.clientX / CELL_SIZE)
  const row = Math.floor(e.clientY / CELL_SIZE)
  const key = `${col},${row}`
  if (key === lastCellKey) return
  lastCellKey = key

  spawnTile(col, row, 1.0)

  // Solo 1 chispa adyacente ocasional para mantener el rastro corto como en GitHub
  if (Math.random() < 0.25) {
    const dx = Math.random() < 0.5 ? -1 : 1
    const dy = Math.random() < 0.5 ? -1 : 1
    spawnTile(col + dx, row + dy, 0.85)
  }

  ensureAnimating()
}

function resizeCanvas() {
  const canvas = canvasRef.value
  if (!canvas) return
  const dpr = window.devicePixelRatio || 1
  const width = window.innerWidth
  const height = window.innerHeight

  canvas.width = Math.floor(width * dpr)
  canvas.height = Math.floor(height * dpr)
  canvas.style.width = `${width}px`
  canvas.style.height = `${height}px`

  const ctx = canvas.getContext('2d')
  if (ctx) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    drawGridLines(ctx, width, height)
  }
}

onMounted(() => {
  resizeCanvas()
  window.addEventListener('resize', resizeCanvas)
  window.addEventListener('mousemove', handleMouseMove, { passive: true })
})

onUnmounted(() => {
  window.removeEventListener('resize', resizeCanvas)
  window.removeEventListener('mousemove', handleMouseMove)
  if (rafId !== null) {
    cancelAnimationFrame(rafId)
  }
})
</script>

<template>
  <div class="fixed inset-0 -z-10 overflow-hidden bg-white">
    <canvas ref="canvasRef" class="block w-full h-full pointer-events-none" />
  </div>
</template>
