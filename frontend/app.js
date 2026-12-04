const fileInput = document.getElementById('videoFile');
const dropzone = document.getElementById('dropzone');
const video = document.getElementById('video');
const videoWrap = document.getElementById('videoWrap');
const startTime = document.getElementById('startTime');
const endTime = document.getElementById('endTime');
const startRange = document.getElementById('startRange');
const endRange = document.getElementById('endRange');
const note = document.getElementById('selectionNote');
const previewBtn = document.getElementById('previewClip');
let videoUrl = null;

function stamp(seconds) {
  seconds = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${String(Math.floor(seconds / 60)).padStart(2,'0')}:${String(seconds % 60).padStart(2,'0')}`;
}
function seconds(value) {
  const parts = String(value).trim().split(':').map(Number);
  if (parts.some(Number.isNaN)) return 0;
  return parts.length === 2 ? parts[0] * 60 + parts[1] : (parts[0] || 0);
}
function updateSelection() {
  const start = seconds(startTime.value);
  const end = seconds(endTime.value);
  if (video.duration && end > video.duration) endTime.value = stamp(video.duration);
  const safeEnd = seconds(endTime.value);
  startRange.value = Math.min(start, Number(startRange.max));
  endRange.value = Math.max(1, Math.min(safeEnd, Number(endRange.max)));
  note.textContent = safeEnd > start ? `Selected length: ${stamp(safeEnd - start)} · ${stamp(start)} to ${stamp(safeEnd)}` : 'End time must be after start time.';
  previewBtn.disabled = !video.src || safeEnd <= start;
}
function loadFile(file) {
  if (!file || !file.type.startsWith('video/')) return;
  if (videoUrl) URL.revokeObjectURL(videoUrl);
  videoUrl = URL.createObjectURL(file);
  video.src = videoUrl;
  videoWrap.classList.remove('hidden');
  dropzone.classList.add('hidden');
  document.getElementById('fileName').textContent = file.name;
  previewBtn.disabled = true;
}
fileInput.addEventListener('change', e => loadFile(e.target.files[0]));
['dragenter','dragover'].forEach(evt => dropzone.addEventListener(evt, e => {e.preventDefault();dropzone.classList.add('drag')}));
['dragleave','drop'].forEach(evt => dropzone.addEventListener(evt, e => {e.preventDefault();dropzone.classList.remove('drag')}));
dropzone.addEventListener('drop', e => loadFile(e.dataTransfer.files[0]));
video.addEventListener('loadedmetadata', () => {
  const duration = Math.floor(video.duration || 0);
  document.getElementById('durationLabel').textContent = stamp(duration);
  startRange.max = Math.max(1, duration);
  endRange.max = Math.max(1, duration);
  startTime.value = '00:00';
  endTime.value = stamp(Math.min(30, duration));
  updateSelection();
});
startTime.addEventListener('change', updateSelection);
endTime.addEventListener('change', updateSelection);
startRange.addEventListener('input', () => {startTime.value = stamp(startRange.value);updateSelection()});
endRange.addEventListener('input', () => {endTime.value = stamp(endRange.value);updateSelection()});
previewBtn.addEventListener('click', () => {
  const start = seconds(startTime.value), end = seconds(endTime.value);
  if (end <= start) return;
  video.currentTime = start;
  video.play();
  const stopAtEnd = () => {
    if (video.currentTime >= end) {
      video.pause();
      video.removeEventListener('timeupdate', stopAtEnd);
    }
  };
  video.addEventListener('timeupdate', stopAtEnd);
});
document.querySelectorAll('.format').forEach(button => button.addEventListener('click', () => {
  document.querySelectorAll('.format').forEach(b => b.classList.remove('active'));
  button.classList.add('active');
}));
