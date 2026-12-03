<template>
  <div class="flex flex-col items-center select-none">
    <div class="velas-logo-outer">
      <div class="velas-logo-inner">
        <img
          src="@/assets/ojos_crop.png"
          alt="Grupo Velas"
          class="velas-eyes-blink"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.velas-logo-outer {
  width: 84px;
  height: 84px;
  border-radius: 9999px;
  background-color: #ffffff;
  border: 3px solid rgba(255, 255, 255, 0.85);
  box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.35), 0 0 18px rgba(56, 189, 248, 0.25);
  display: flex;
  align-items: center;
  justify-content: center;
  animation: pulsoSuave 3s infinite ease-in-out;
}

.velas-logo-inner {
  width: 66px;
  height: 66px;
  border-radius: 9999px;
  background-color: #0a0f1a;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.6);
}

.velas-eyes-blink {
  width: 54px;
  height: auto;
  object-fit: contain;
  transform-origin: center center;
  animation: parpadeoOjos 2.4s infinite ease-in-out;
  will-change: transform;
}

@keyframes parpadeoOjos {
  0%,
  42%,
  46%,
  100% {
    transform: scaleY(1);
  }
  44% {
    transform: scaleY(0.08);
  }
}

@keyframes pulsoSuave {
  0%,
  100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.03);
  }
}
</style>
