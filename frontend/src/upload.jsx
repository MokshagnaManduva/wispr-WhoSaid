// Sending an audio or video file to WhoSaid: the checks, the upload itself, and a file dropped anywhere on the
// page. Shared by the two screens that take files: New conversation (a button and a drop zone) and Conversations
// (drop only, invisible until a file is dragged over the page).
import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { go } from './App.jsx'
import { Icon } from './ui.jsx'

export const ACCEPT = 'audio/*,video/*,.webm,.ogg,.opus,.mp3,.m4a,.mp4,.aac,.wav,.flac,.3gp,.3g2,.amr,.mov,.mkv,.caf,.m4v,.avi,.mpg,.mpeg,.wmv,.flv,.ts'

// `busy` and `error` are the screen's own ("upload", "upload-video", or whatever else the screen is busy with:
// a file is not taken while anything is in progress), so the screen shows them where it wants.
export function useUpload(status) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [fileName, setFileName] = useState('') // the file being sent, for the screens that say so

  const limits = { upload_mb: 50, video_mb: 500, minutes: 30, ...(status.limits || {}) }
  // An audio file or a video (its sound is taken out on the WhoSaid computer; the video itself is not kept).
  // `e` is the file input's change event or a drop.
  const upload = async (e) => {
    const file = e.target?.files?.[0] || e.dataTransfer?.files?.[0]
    if (e.target?.type === 'file' && e.target.value) e.target.value = ''
    if (!file || busy) return
    if (!/^(audio|video)\//.test(file.type) && !/\.(webm|ogg|oga|opus|mp3|m4a|mp4|aac|wav|flac|3gp|3g2|amr|mov|mkv|caf|m4v|avi|mpg|mpeg|wmv|flv|ts)$/i.test(file.name)) {
      setError('That isn\'t an audio or video file. Try an MP3, M4A, WAV, a WhatsApp voice note, or an MP4 or MOV video.')
      return
    }
    const video = /^video\//.test(file.type) || /\.(mp4|mov|mkv|m4v|avi|mpg|mpeg|wmv|flv|ts|3gp|3g2)$/i.test(file.name)
    const limit = video ? limits.video_mb : limits.upload_mb
    if (file.size > limit * 1024 * 1024) {
      setError(`That ${video ? 'video' : 'file'} is too big. The limit is ${limit} MB${video ? '' : ' for audio'}.`)
      return
    }
    setBusy(video ? 'upload-video' : 'upload')
    setFileName(file.name)
    setError('')
    try {
      const { id } = await api.upload(file, file.name.replace(/\.[^.]+$/, ''))
      go(`processing/${id}`)
    } catch (err) { setError(err.message); setBusy('') }
  }

  // A file dragged over the window, wherever it is (the top bar and the empty space under a short page too):
  // the whole page becomes the place to drop it. Listening on the window also keeps a file dropped beside the
  // content from opening in the browser in place of the app.
  const latest = useRef(upload)
  latest.current = upload
  useEffect(() => {
    // Enter and leave fire for every element the pointer crosses: count them, so the veil doesn't flicker.
    let depth = 0
    const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files')
    const dragIn = (e) => { if (!hasFiles(e)) return; e.preventDefault(); if (e.type === 'dragenter') depth += 1; setDragging(true) }
    const dragOut = (e) => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) setDragging(false) }
    const drop = (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth = 0; setDragging(false); latest.current(e) }
    window.addEventListener('dragenter', dragIn)
    window.addEventListener('dragover', dragIn)
    window.addEventListener('dragleave', dragOut)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', dragIn)
      window.removeEventListener('dragover', dragIn)
      window.removeEventListener('dragleave', dragOut)
      window.removeEventListener('drop', drop)
    }
  }, [])

  return { busy, setBusy, error, setError, limits, upload, dragging, fileName }
}

// Over the whole page while a file is being dragged across it.
export function DropVeil({ show }) {
  if (!show) return null
  return (
    <div className="drop-veil" aria-hidden="true">
      <div><Icon name="upload" size={30} /><b>Drop it to upload</b>
        <span>An audio file, a WhatsApp voice note or a video. From a video, only the sound is used.</span></div>
    </div>
  )
}
