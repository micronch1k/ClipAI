import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export type Lang = "en" | "ru";

const STORAGE_KEY = "clipai.lang";

export const en = {
  // App & Header
  appTitle: "ClipAI · Local studio",
  create: "Create clips",
  projects: "Projects",
  templates: "Templates",
  guide: "Import a video, choose a template and review your clips.",
  recent: "Recent projects",
  quick: "Quick Generate",
  advanced: "Advanced Studio",
  campaignChoice: "Campaign",
  resetStyle: "Reset style defaults",
  forProject: "Choose a template for this project.",
  forNew: "Choose a default template for new projects.",
  podcastDesc: "Balanced cuts and speech emphasis",
  gameDesc: "Fast pacing, full gameplay view",
  eduDesc: "Keep demonstrations and pauses intact",
  cleanDesc: "Natural pacing without automatic zoom",
  duration: "Clip length",
  seconds: "sec",
  generate: "Generate clips",
  needConsent: "Allow this provider in Advanced Studio or switch to Local V4.",
  imported: "Video imported",
  analyzing: "Transcribing and analyzing",
  selecting: "Selecting moments",
  rendering: "Rendering previews",
  readyReview: "Ready for review",
  exporting: "Exporting MP4",
  exported: "Export complete",
  failedJob: "Processing failed. Check the queue and retry.",
  cancelledJob: "Cancelled. Generate again or resume from the queue.",
  retryCancelled:
    "Preview cancelled. Choose Render preview to retry this version.",
  retryFailed:
    "Preview failed. Check details, then choose Render preview to retry this version.",
  templateScope:
    "Preset and layout apply to the next generation. Saved clips keep their settings.",
  newLayout: "Layout for new clips",
  clipLayout: "This clip’s layout",
  recommendedLayout: "Auto (recommended)",
  experimentalSpeaker: "Active speaker (experimental)",
  experimentalSpeakerNote:
    "Experimental active speaker framing for new Auto clips. May follow the wrong person or miss a turn.",
  speakerLayout: "Speaker",
  framingGroup: "Interview / Group",
  fullLayout: "Full frame",
  waitingJob: "Paused. See the queue to resume.",
  zero: "No suitable moments. Try another length or trim manually in Advanced Studio.",
  emptyPreview: "Generate clips to see your vertical preview here.",
  needsPreview: "Render this version to review it.",
  loadingClip: "Loading preview…",
  badClip: "Preview unavailable. Render again.",
  reviewed: "Approved",
  clips: "Your clips",
  editClip: "Edit",
  renderClip: "Render preview",
  queued: "Queued",
  noDraft: "No version yet. Retry generation.",
  transcriptDone: "Transcript ready. Generate clips to select moments.",
  downloadClip: "Download MP4",
  exportClip: "Export",
  detailsJob: "Details",
  sourceClips: "Source video",
  previewTitle: "Vertical preview",
  navStudio: "Studio",
  navQueue: "Processing queue",
  navOutcomes: "Publication outcomes",
  navDoctor: "Settings & diagnostics",
  localBadge: "● LOCAL",
  langSwitchAria: "Interface language",
  connectionLost: "Connection lost. Retrying…",
  requestFailed: "Request failed",
  uploadInterrupted: "Upload interrupted. Retry.",
  checkingVideo: "Checking video…",
  copying: "Copying…",
  copiedPercent: "{n}% copied",

  // Library / Sidebar
  library: "Library",
  rightsLabel: "I have permission to edit and distribute this file",
  importVideo: "＋ Import video",
  directHttps: "Direct HTTPS",
  directHttpsNote: "Public video downloads only. No signed URLs or redirects.",
  importLink: "Import link",
  managedCopy: "Managed copy · {gb} GB free",
  projectStorage: "Project storage",
  deleteProject: "Delete project…",
  deleteConfirm:
    "Delete the managed copy, edits, exports and outcomes for {name}? The external original stays untouched. Type DELETE.",
  deleteKeyword: "DELETE",

  // Empty Studio Intro
  introStep: "01  /  START A PROJECT",
  introTitle: "Choose a video to clip",
  introBody:
    "Confirm your rights and import a local file from the library. Your original stays untouched.",
  introOffline: "Manual editing and export work offline.",

  // Doctor
  localDiagnostics: "Local diagnostics",
  docFfmpeg: "FFmpeg",
  docFfprobe: "FFprobe",
  docH264: "H.264 encoder (libx264)",
  docAac: "AAC encoder",
  docLibass: "Subtitles (libass)",
  docFreeGb: "Free disk space",
  docWhisper: "Whisper installed",
  docCachedModels: "Cached Whisper models",
  docWhisperModel: "Default Whisper model",
  docGeminiModel: "Gemini model",
  docKeyConfigured: "API key configured",
  docFreeConfirmed: "Free tier confirmed",
  docImages: "Image uploads allowed",
  yes: "Yes",
  no: "No",
  none: "None",
  notConfigured: "Not configured",
  gbUnit: "{v} GB",
  geminiHistory: "Groq and Gemini request history · shared limits",
  limits: "Limits",
  requests: "Requests",
  noRequestsYet: "No requests recorded yet.",

  // Queue
  jobsHeading: "Jobs · Five shared slots",
  noJobsYet: "No jobs yet",
  pause: "pause",
  cancel: "cancel",
  resume: "Resume",
  trackingFallback: "(tracking fallback)",

  // Editor & Timeline
  silent: "Silent",
  draftRecoverable: "Unsaved draft · recoverable on reload in this tab",
  draftMemoryOnly:
    "Draft in memory only. Browser storage failed. Save a version before reloading.",
  draftOlderParent: " Based on an older revision.",
  retryOpeningEditor: "Retry opening editor",
  revisionAria: "Revision",
  newClip: "New clip",
  draftSuffix: " · draft",
  cannotReadDraft:
    "Cannot read draft. Restore browser storage access and retry.",
  invalidDraft:
    "Invalid draft. Retry after restoring the record or explicitly discard it.",
  editingLocked: " Editing is locked. The stored record has not been replaced.",
  retryRecovery: "Retry recovery",
  discardDamagedDraft: "Discard damaged draft",
  discardDamagedConfirm: "Permanently discard this damaged draft only?",
  savedRevisionReadOnly: "Saved revision · read only",
  compareWithParent: "Compare with parent revision",
  parent: "Parent",
  thisRevision: "This revision",
  setIn: "Set in",
  setOut: "Set out",
  playbackSpeed: "Playback speed",
  sourceTime: "Source · {s}s",
  previewOutOfDate: "Preview out of date",
  previewPlaceholder: "9 : 16 preview",
  inSeconds: "In · s",
  outSeconds: "Out · s",
  framing: "Framing",
  framingFit: "Fit frame",
  framingCrop: "Crop",
  framingStage: "Full screen · blurred surround",
  framingStream: "Webcam + screen",
  framingTrack: "Follow face",
  framingSplit: "Auto split",
  framingManualSplit: "Manual split",
  horizontal: "Horizontal",
  vertical: "Vertical",
  exportRes: "Export",
  renderedSummary:
    "Rendered · {layout} · {captions} caption frames · {zooms} verified zooms",
  timingOverlaysAudio: "Timing, overlays & audio · {zooms} zooms · {cuts} cuts",
  levelOriginalAudio: "Level original audio",
  edgeFade: "Edge fade · ms",
  warmth: "Warmth · {v}",
  addZoomAtPlayhead: "Add zoom at playhead",
  removeAllZooms: "Remove all zooms",
  peakSeconds: "Peak · s",
  scale: "Scale",
  ramp: "Ramp",
  hold: "Hold",
  removeZoom: "Remove zoom",
  textColor: "Text color",
  darkBox: "Dark box",
  lines: "Lines",
  shadow: "Shadow",
  intensity: "Intensity",
  bottomCrop: "Bottom crop",
  audioTrack: "Audio track",
  emphasizePlayhead: "Emphasize at playhead +6%",
  clearZoom: "Clear zoom at {s}s",
  crf: "CRF",
  textSize: "Text size",
  bottomMargin: "Bottom margin",
  panelCaptions:
    "Captions are fitted between participant panels. Full-frame fallback uses the saved margin.",
  font: "Font",
  outline: "Outline",
  wordsPerLine: "Words per line",
  accent: "Accent",
  openingHook: "Opening hook",
  approveExactHook: "Approve exact hook",
  hookSuggestions: "Hook suggestions · verify against source",
  removedPausesOutput: "{cuts} removed pauses · Output {s}s",
  restoreCut: "Restore {a}–{b}",

  // Captions
  decodeDifference: "Decodes differ",
  repeatWord: "Possible repeat",
  weakWord: "Low confidence",
  unknownWord: "Unknown confidence",
  checkTerm: "Name, term or number",
  listenCheck: "Check against source audio",
  checkedWord: "Reviewed",
  useSpelling: "Use spelling",
  captionsCount: "Captions · {n}",
  addCaption: "＋ Add caption",
  importSrt: "Import SRT",
  templateAria: "Template",
  burnCaptions: "Burn captions",
  untimedPlainNote: "Untimed phrases use plain captions.",
  from: "From",
  to: "To",
  captionAria: "Caption",
  moveInsideClip: "Move inside the clip or extend the out point.",
  useSmallerSrt: "Use a smaller SRT file",
  replaceCuesConfirm: "Replace all caption cues?",

  // Actions bar
  saveVersion: "Save version",
  discardDraft: "Discard draft",
  discardDraftConfirm: "Discard this draft and restore the saved version?",
  preview: "Preview",
  exportMp4: "Export MP4",
  approveVersion: "Approve version",
  scoreOriginalNote:
    "Score refers to the original selection. Verify your edited version before approving.",
  branchConfirm:
    "A newer revision exists. Save a separate branch from this older version?",
  parentMissing: "Parent missing. Draft retained.",
  draftCleanupFailed:
    "Version saved, but draft cleanup failed. Check browser permissions before discarding the retained draft.",
  noCaptionsApproveConfirm:
    "No captions in this range. Approve without subtitles? Use Auto Edit Range to transcribe and style the selection.",
  reviewConfirmSuffix:
    "\nConfirm that you reviewed the exact preview and campaign rules.",
  revisionOtherProject: "Revision belongs to another project.",

  // Analysis panel
  editingPreset: "Editing preset",
  customizePreset: "Customize preset",
  presetBrowserNote:
    "Settings stay in this browser for this source. Camera coordinates are fractions of the original frame.",
  contentOverride: "Content override",
  composition: "Composition",
  autoFraming: "Automatic",
  soloPodcast: "Single-speaker podcast",
  groupPodcast: "Multi-speaker podcast",
  interviewGenre: "Interview",
  gamingGenre: "Gaming livestream",
  reactionGenre: "Reaction",
  educationGenre: "Educational",
  screenGenre: "Screen recording",
  speakerGenre: "Talking head",
  mixedGenre: "Mixed",
  smartFramingNote:
    "Choose Full screen for slides or demonstrations. Uncertain tracking keeps the full frame. Automatic zoom is limited to 1.07× for speakers and 1.04× for screens.",
  pacing: "Pacing",
  naturalNoCuts: "Natural (automatic cuts off)",
  replaceCuts: "Replace the current cuts with the suggested cuts?",
  captionStyle: "Caption style",
  presetOpt: "Preset",
  highlight: "Highlight",
  levelAudio: "Level audio",
  disableZoomSource: "Disable zoom for this source",
  disableZoomAll: "Disable automatic zoom across projects",
  maxZoom: "Max zoom ×",
  spacingMs: "spacing · ms",
  rampMs: "ramp · ms",
  holdMs: "hold · ms",
  resetPreset: "Reset preset",
  reuseWebcam: "Reuse manual webcam region for this source",
  selectFromSource: "Select from current source frame",
  closeFrame: "Close frame",
  webcamLeft: "Webcam left",
  webcamTop: "Webcam top",
  webcamWidth: "Webcam width",
  webcamHeight: "Webcam height",
  loadFrameFirst: "Load a source frame in the player first.",
  createVariant: "Create variant with preset",
  highlightProvider: "Highlight provider",
  providerLocal: "Local",
  providerGroq: "Groq",
  providerGemini: "Gemini",
  localRunsOfflineNote: "Find offline highlights runs locally.",
  providerPrivacyGroq:
    "Transcript windows, numeric evidence, audience and campaign fields go to Groq (text only). Exclude confidential material. Confirm free access without billing before proceeding.",
  providerPrivacyGemini:
    "Transcript windows, numeric evidence, audience and campaign fields go to Google Gemini. Free-tier content may be used to improve services. Exclude confidential material. Confirm free access without billing before proceeding.",
  authorizeProvider:
    "I authorize text and numeric evidence for this project · {model}",
  providerRubric: "{provider} rubric {n}/100",
  geminiPrivacyNote:
    "Optional Gemini analysis sends transcript windows, evidence and campaign details to Google. Free-tier content may be used to improve services. Exclude confidential material.",
  authorizeGemini:
    "I authorize text and numeric evidence for this project · {model}",
  modelUnset: "Model unset",
  autoGenerateClips: "Auto Generate Clips",
  findOfflineHighlights: "Find offline highlights",
  findOfflineTitle:
    "Look for complete exchanges, recurring topics and conclusions without cloud analysis. Check context manually.",
  autoEditRange: "Auto Edit Range",
  rangeSummary: "Range · {a}–{b}s · {model} / {lang}",
  chooseCachedModel:
    "Choose a cached model or allow download under Transcription & moments.",
  transcriptionMoments: "Transcription & moments",
  wordsSuffix: "· {n} words",
  whisperCpu: "Whisper CPU",
  language: "Language",
  allowModelDownload: "Allow first model download from Hugging Face",
  audiencePlaceholder: "Audience, niche, platform",
  minimumS: "minimum · s",
  maximumS: "maximum · s",
  scoreProfileAria: "Score profile",
  secondReview: "Second review of shortlisted clips · extra requests",
  authorizeStills: "Authorize selected stills",
  disabledInEnv: "· disabled in .env",
  transcribeLocally: "Transcribe locally",
  openTopDraft: "Open top draft",
  originalSrt: "Original SRT",
  replaceCaptionsFromTranscript: "Replace captions from transcript",
  replaceCaptionsConfirm: "Replace caption corrections from the transcript?",
  shortenMeasuredPauses: "Shorten measured pauses",
  findWordsPlaceholder: "Find words or moments",
  lowConfidence: "Low confidence · ",
  reviewEdit: "Review edit",
  downloadMp4: "Download MP4",
  excludedRanges: "Excluded ranges · up to 12 examples",
  selectionRangeNote:
    "Selection range · {range} s · Verify current rules before approval.",
  offlineHeuristic: "Offline heuristic {n}/100",
  geminiRubric: "Gemini rubric {n}/100",
  unscored: "Unscored",
  windowsSuffix: "{w} windows",
  reviewRangeBtn: "Review {a}–{b}s",
  variantBtn: "Variant {i}",
  inShort: "In",
  outShort: "Out",

  // Campaign panel
  campaignBatch: "Campaign & batch",
  generic: "Generic",
  activeCampaignAria: "Active campaign",
  profileNamePlaceholder: "Profile name",
  offerRefPlaceholder: "Offer reference",
  rulesChecked: "Rules checked",
  minimumSeconds: "minimum seconds",
  maximumSeconds: "maximum seconds",
  eligibleAria: "Eligible: {platform}",
  copyAria: "{platform} copy",
  whopInstructions: "Whop instructions",
  originalInstructions:
    "Original instructions · saved locally with the profile",
  reviewExtractedRules: "Review extracted rules",
  suggestedFieldsNote:
    "Suggested fields · check each value. Unlisted settings stay unchanged.",
  manualReviewPrefix: "Manual review · {line}",
  confirmProposedFields: "Confirm proposed fields",
  useManualFields: "Use manual fields instead",
  confirmedStatusNote:
    "Review the editable fields, then save to attach. Check all unsupported instructions manually.",
  automaticChecksNote:
    "Automatic checks · duration, literal exclusions, captions, cuts, zoom and disclosure in platform copy. Topics guide ranking. Meaning, eligibility, logos and posting rules need human review.",
  topicsLabel: "Preferred topics",
  topicsPlaceholder: "camera, exposure, lighting",
  excludedLabel: "Exclude exact phrases",
  excludedPlaceholder: "betting, casino",
  disclosureLabel: "Disclosure in platform text",
  disclosurePlaceholder: "#ad",
  rulesNotesLabel: "Additional rules & requirements",
  rulesNotesPlaceholder:
    "Audience, eligible source, tags, restrictions, visual requirements",
  createAndAttach: "Create & attach",
  updateSharedProfile: "Update shared profile",
  saveCampaignConfirm: "Save these rules and attach to this project? ",
  saveCampaignShared:
    "All projects using this shared profile will require review of changed rules.",
  saveCampaignLocal: "Review the attached rules before approval.",
  platformTextNote:
    "Platform text · required when a disclosure is set. Saved with this revision. Nothing is published.",
  includeDisclosureNote: "Include in each populated platform field · {d}",
  suggestCopyGemini: "Suggest copy with Gemini",
  requesting: "Requesting…",
  suggestCopyConfirm:
    "Send this clip’s caption text and attached campaign details to Google Gemini? Free-tier inputs may be used to improve services. This will replace your platform drafts.",
  checkCurrentEdit: "Check current edit",
  exportSelected: "Export selected ({n})",

  // Outcomes
  publicationOutcomes: "Publication outcomes",
  exportField: "Export",
  noCompletedExports: "No completed exports yet",
  platformField: "Platform",
  publishedField: "Published",
  campaignStatusField: "Campaign status",
  postUrlField: "Post URL",
  recordObservation: "Record observation",
  outcomesNote:
    "Empty values stay unknown. Cohorts are descriptive. Repeated observations can bias medians.",
  history: "History",
  scoringProfiles: "Scoring profiles",
  scoringProfilesNote:
    "Select a saved version during analysis. The original remains available.",
  sourceProfileAria: "Source profile",
  profileNameAria: "Profile name",
  threshold: "Threshold",
  saveNewProfile: "Save new profile",
  limitedSample: "· Limited sample",
  medianViews: "Median views",
  unknown: "unknown",

  // Rules checkboxes
  rule_captions: "Captions required",
  rule_no_cuts: "No cuts",
  rule_no_zoom: "No zoom",
};

export type MessageKey = keyof typeof en;

export const ru: Record<MessageKey, string> = {
  // App & Header
  appTitle: "ClipAI · Локальная студия",
  create: "Создать клипы",
  projects: "Проекты",
  templates: "Шаблоны",
  guide: "Загрузите видео, выберите шаблон и просмотрите клипы.",
  recent: "Последние проекты",
  quick: "Быстрое создание",
  advanced: "Расширенная студия",
  campaignChoice: "Кампания",
  resetStyle: "Сбросить настройки стиля",
  forProject: "Выберите шаблон для этого проекта.",
  forNew: "Выберите шаблон для новых проектов.",
  podcastDesc: "Умеренные склейки и акценты в речи",
  gameDesc: "Быстрый темп и весь игровой экран",
  eduDesc: "Показ целиком, с сохранением пауз",
  cleanDesc: "Естественный темп без автоматического зума",
  duration: "Длина клипа",
  seconds: "сек",
  generate: "Создать клипы",
  needConsent:
    "Разрешите обработку в расширенной студии или выберите Local V4.",
  imported: "Видео загружено",
  analyzing: "Расшифровка и анализ",
  selecting: "Выбор фрагментов",
  rendering: "Подготовка превью",
  readyReview: "Готово к просмотру",
  exporting: "Экспорт MP4",
  exported: "Экспорт завершён",
  failedJob: "Ошибка обработки. Проверьте очередь и повторите попытку.",
  cancelledJob: "Отменено. Запустите снова или продолжите из очереди.",
  retryCancelled:
    "Превью отменено. Нажмите «Создать превью», чтобы повторить для этой версии.",
  retryFailed:
    "Ошибка превью. Проверьте подробности и нажмите «Создать превью» для этой версии.",
  templateScope:
    "Шаблон и кадрирование применятся при следующем создании клипов. Сохранённые версии не изменятся.",
  newLayout: "Кадрирование новых клипов",
  clipLayout: "Кадрирование этого клипа",
  recommendedLayout: "Авто (рекомендуется)",
  experimentalSpeaker: "Активный спикер (экспериментально)",
  experimentalSpeakerNote:
    "Экспериментальное кадрирование по активному спикеру для новых клипов в режиме «Авто». Возможны ошибки выбора человека и пропуски реплик.",
  speakerLayout: "Один спикер",
  framingGroup: "Интервью / Группа",
  fullLayout: "Весь кадр",
  waitingJob: "Приостановлено. Продолжите в очереди.",
  zero: "Подходящих моментов нет. Измените длину или обрежьте видео в расширенной студии.",
  emptyPreview: "Создайте клипы, чтобы увидеть вертикальное превью.",
  needsPreview: "Создайте превью этой версии для просмотра.",
  loadingClip: "Загрузка превью…",
  badClip: "Превью недоступно. Создайте его заново.",
  reviewed: "Одобрено",
  clips: "Ваши клипы",
  editClip: "Изменить",
  renderClip: "Создать превью",
  queued: "В очереди",
  noDraft: "Версия не создана. Запустите снова.",
  transcriptDone: "Расшифровка готова. Создайте клипы для выбора фрагментов.",
  downloadClip: "Скачать MP4",
  exportClip: "Экспорт",
  detailsJob: "Подробнее",
  sourceClips: "Исходное видео",
  previewTitle: "Вертикальное превью",
  navStudio: "Студия",
  navQueue: "Очередь обработки",
  navOutcomes: "Результаты публикаций",
  navDoctor: "Настройки и диагностика",
  localBadge: "● ЛОКАЛЬНО",
  langSwitchAria: "Язык интерфейса",
  connectionLost: "Соединение потеряно. Повтор…",
  requestFailed: "Ошибка запроса",
  uploadInterrupted: "Загрузка прервана. Повторите попытку.",
  checkingVideo: "Проверка видео…",
  copying: "Копирование…",
  copiedPercent: "Скопировано {n}%",

  // Library / Sidebar
  library: "Библиотека",
  rightsLabel: "У меня есть права на монтаж и распространение этого файла",
  importVideo: "＋ Импорт видео",
  directHttps: "Прямая ссылка HTTPS",
  directHttpsNote:
    "Только прямые публичные видеоссылки. Без подписанных URL и редиректов.",
  importLink: "Импорт по ссылке",
  managedCopy: "Локальная копия · свободно {gb} ГБ",
  projectStorage: "Хранилище проекта",
  deleteProject: "Удалить проект…",
  deleteConfirm:
    "Удалить управляемую копию, правки, экспорты и результаты для {name}? Внешний оригинал останется нетронутым. Введите DELETE.",
  deleteKeyword: "DELETE",

  // Empty Studio Intro
  introStep: "01  /  НАЧАЛО РАБОТЫ",
  introTitle: "Выберите видео для нарезки",
  introBody:
    "Подтвердите права и импортируйте локальный файл из библиотеки. Оригинал останется нетронутым.",
  introOffline: "Ручной монтаж и экспорт работают офлайн.",

  // Doctor
  localDiagnostics: "Локальная диагностика",
  docFfmpeg: "FFmpeg",
  docFfprobe: "FFprobe",
  docH264: "Кодек H.264 (libx264)",
  docAac: "Кодек AAC",
  docLibass: "Субтитры (libass)",
  docFreeGb: "Свободное место на диске",
  docWhisper: "Whisper установлен",
  docCachedModels: "Локальные модели Whisper",
  docWhisperModel: "Модель Whisper по умолчанию",
  docGeminiModel: "Модель Gemini",
  docKeyConfigured: "API-ключ настроен",
  docFreeConfirmed: "Бесплатный тариф подтверждён",
  docImages: "Отправка изображений разрешена",
  yes: "Да",
  no: "Нет",
  none: "Нет",
  notConfigured: "Не настроено",
  gbUnit: "{v} ГБ",
  geminiHistory: "История запросов Groq и Gemini · общие лимиты",
  limits: "Лимиты",
  requests: "Запросы",
  noRequestsYet: "Запросов пока нет.",

  // Queue
  jobsHeading: "Задачи · Пять общих слотов",
  noJobsYet: "Задач пока нет",
  pause: "Пауза",
  cancel: "Отмена",
  resume: "Продолжить",
  trackingFallback: "(резервный режим трекинга)",

  // Editor & Timeline
  silent: "Без звука",
  draftRecoverable:
    "Несохранённый черновик · восстановится при перезагрузке вкладки",
  draftMemoryOnly:
    "Черновик только в памяти. Хранилище браузера недоступно. Сохраните версию перед перезагрузкой.",
  draftOlderParent: " На основе более ранней версии.",
  retryOpeningEditor: "Повторить открытие редактора",
  revisionAria: "Версия",
  newClip: "Новый клип",
  draftSuffix: " · черновик",
  cannotReadDraft:
    "Не удаётся прочитать черновик. Восстановите доступ к хранилищу браузера и повторите.",
  invalidDraft:
    "Повреждённый черновик. Повторите восстановление или явно удалите его.",
  editingLocked:
    " Редактирование заблокировано. Сохранённая запись не изменена.",
  retryRecovery: "Повторить восстановление",
  discardDamagedDraft: "Удалить повреждённый черновик",
  discardDamagedConfirm:
    "Безвозвратно удалить только этот повреждённый черновик?",
  savedRevisionReadOnly: "Сохранённая версия · только чтение",
  compareWithParent: "Сравнить с родительской версией",
  parent: "Родитель",
  thisRevision: "Эта версия",
  setIn: "Начало",
  setOut: "Конец",
  playbackSpeed: "Скорость воспроизведения",
  sourceTime: "Исходник · {s} с",
  previewOutOfDate: "Предпросмотр устарел",
  previewPlaceholder: "Предпросмотр 9 : 16",
  inSeconds: "Начало · с",
  outSeconds: "Конец · с",
  framing: "Кадрирование",
  framingFit: "Вписать кадр",
  framingCrop: "Обрезка (Crop)",
  framingStage: "Весь экран · размытый фон",
  framingStream: "Вебкамера + экран",
  framingTrack: "Следить за лицом",
  framingSplit: "Автосплит",
  framingManualSplit: "Ручной сплит",
  horizontal: "По горизонтали",
  vertical: "По вертикали",
  exportRes: "Экспорт",
  renderedSummary:
    "Отрендерено · {layout} · {captions} кадров субтитров · {zooms} зумов",
  timingOverlaysAudio:
    "Тайминг, оверлеи и звук · {zooms} зумов · {cuts} склеек",
  levelOriginalAudio: "Выровнять громкость звука",
  edgeFade: "Затухание краёв · мс",
  warmth: "Теплота · {v}",
  addZoomAtPlayhead: "Добавить зум на текущем кадре",
  removeAllZooms: "Удалить все зумы",
  peakSeconds: "Пик · с",
  scale: "Масштаб",
  ramp: "Плавность",
  hold: "Удержание",
  removeZoom: "Удалить зум",
  textColor: "Цвет текста",
  darkBox: "Тёмная подложка",
  lines: "Строки",
  shadow: "Тень",
  intensity: "Интенсивность",
  bottomCrop: "Нижний кроп",
  audioTrack: "Аудиодорожка",
  emphasizePlayhead: "Акцент-зум на кадре +6%",
  clearZoom: "Убрать зум на {s} с",
  crf: "CRF",
  textSize: "Размер текста",
  bottomMargin: "Отступ снизу",
  panelCaptions:
    "Субтитры размещаются между участниками. Для полного кадра используется сохранённый отступ.",
  font: "Шрифт",
  outline: "Обводка",
  wordsPerLine: "Слов в строке",
  accent: "Акцент",
  openingHook: "Вступительный хук",
  approveExactHook: "Утвердить точный текст хука",
  hookSuggestions: "Предложенные хуки · сверьте с исходником",
  removedPausesOutput: "Удалено пауз: {cuts} · Итоговая длительность {s} с",
  restoreCut: "Вернуть {a}–{b}",

  // Captions
  decodeDifference: "Варианты распознавания расходятся",
  repeatWord: "Возможный повтор",
  weakWord: "Низкая уверенность",
  unknownWord: "Уверенность неизвестна",
  checkTerm: "Имя, термин или число",
  listenCheck: "Сверьте с исходной записью",
  checkedWord: "Проверено",
  useSpelling: "Применить вариант",
  captionsCount: "Субтитры · {n}",
  addCaption: "＋ Добавить субтитр",
  importSrt: "Импорт SRT",
  templateAria: "Стиль субтитров",
  burnCaptions: "Вшить субтитры",
  untimedPlainNote: "Фразы без пословных таймингов выводятся обычным текстом.",
  from: "От",
  to: "До",
  captionAria: "Субтитр",
  moveInsideClip: "Переместите курсор внутрь клипа или сдвиньте конец.",
  useSmallerSrt: "Используйте SRT-файл меньшего размера",
  replaceCuesConfirm: "Заменить все текущие субтитры?",

  // Actions bar
  saveVersion: "Сохранить версию",
  discardDraft: "Сбросить черновик",
  discardDraftConfirm: "Сбросить черновик и вернуть сохранённую версию?",
  preview: "Предпросмотр",
  exportMp4: "Экспорт MP4",
  approveVersion: "Одобрить версию",
  scoreOriginalNote:
    "Оценка относится к исходному выбору. Проверьте отредактированную версию перед одобрением.",
  branchConfirm:
    "Существует более новая версия. Сохранить отдельную ветку от этой?",
  parentMissing: "Родительская версия не найдена. Черновик сохранён.",
  draftCleanupFailed:
    "Версия сохранена, но черновик не удалось очистить. Проверьте права хранилища браузера.",
  noCaptionsApproveConfirm:
    "В этом диапазоне нет субтитров. Одобрить без субтитров?",
  reviewConfirmSuffix:
    "\nПодтвердите, что вы проверили точный предпросмотр и правила кампании.",
  revisionOtherProject: "Версия принадлежит другому проекту.",

  // Analysis panel
  editingPreset: "Пресет монтажа",
  customizePreset: "Настроить пресет",
  presetBrowserNote:
    "Настройки сохраняются в браузере для этого исходника. Координаты камеры задаются долями исходного кадра.",
  contentOverride: "Тип контента",
  composition: "Композиция",
  autoFraming: "Автоматически",
  soloPodcast: "Подкаст с одним ведущим",
  groupPodcast: "Подкаст с несколькими участниками",
  interviewGenre: "Интервью",
  gamingGenre: "Игровой стрим",
  reactionGenre: "Реакция",
  educationGenre: "Обучающее видео",
  screenGenre: "Запись экрана",
  speakerGenre: "Говорящий в кадре",
  mixedGenre: "Смешанный формат",
  smartFramingNote:
    "Для слайдов и демонстраций выберите «Весь экран». При ненадёжном отслеживании сохраняется весь кадр. Автозум ограничен до 1,07× для лиц и 1,04× для экрана.",
  pacing: "Темп",
  naturalNoCuts: "Естественный (без автосклеек)",
  replaceCuts: "Заменить текущие склейки предложенными?",
  captionStyle: "Стиль субтитров",
  presetOpt: "Из пресета",
  highlight: "Цвет выделения",
  levelAudio: "Выравнивать звук",
  disableZoomSource: "Отключить зум для этого видео",
  disableZoomAll: "Отключить автозум для всех проектов",
  maxZoom: "Макс. зум ×",
  spacingMs: "интервал · мс",
  rampMs: "вход · мс",
  holdMs: "удержание · мс",
  resetPreset: "Сбросить пресет",
  reuseWebcam: "Запомнить область вебкамеры для этого видео",
  selectFromSource: "Выделить на текущем кадре исходника",
  closeFrame: "Закрыть кадр",
  webcamLeft: "Вебкамера слева",
  webcamTop: "Вебкамера сверху",
  webcamWidth: "Ширина вебкамеры",
  webcamHeight: "Высота вебкамеры",
  loadFrameFirst: "Сначала загрузите кадр исходного видео в плеере.",
  createVariant: "Создать вариант с пресетом",
  highlightProvider: "Источник подбора",
  providerLocal: "Локально",
  providerGroq: "Groq",
  providerGemini: "Gemini",
  localRunsOfflineNote: "Поиск офлайн-моментов выполняется локально.",
  providerPrivacyGroq:
    "Фрагменты расшифровки, числовые метрики, данные аудитории и кампании отправляются в Groq (только текст). Не отправляйте конфиденциальные материалы. Подтвердите бесплатный доступ без биллинга перед запуском.",
  providerPrivacyGemini:
    "Фрагменты расшифровки, числовые метрики, данные аудитории и кампании отправляются в Google Gemini. Бесплатный тариф может использоваться для улучшения сервисов. Не отправляйте конфиденциальные материалы. Подтвердите бесплатный доступ без биллинга перед запуском.",
  authorizeProvider:
    "Разрешаю отправку текста и числовых данных для этого проекта · {model}",
  providerRubric: "Оценка {provider} {n}/100",
  geminiPrivacyNote:
    "Опциональный анализ Gemini отправляет фрагменты расшифровки, метрики и данные кампании в Google. Бесплатный тариф может использоваться для улучшения сервисов. Не отправляйте конфиденциальные материалы.",
  authorizeGemini:
    "Разрешаю отправку текста и числовых данных для этого проекта · {model}",
  modelUnset: "Модель не задана",
  autoGenerateClips: "Автоподбор клипов",
  findOfflineHighlights: "Найти офлайн-моменты",
  findOfflineTitle:
    "Поиск завершённых реплик, повторяющихся тем и выводов без облачного анализа. Контекст нужно проверить вручную.",
  autoEditRange: "Автомонтаж диапазона",
  rangeSummary: "Диапазон · {a}–{b} с · {model} / {lang}",
  chooseCachedModel:
    "Выберите локальную модель или разрешите загрузку в разделе «Расшифровка и моменты».",
  transcriptionMoments: "Расшифровка и моменты",
  wordsSuffix: "· {n} слов",
  whisperCpu: "Whisper (CPU)",
  language: "Язык",
  allowModelDownload: "Разрешить первую загрузку модели с Hugging Face",
  audiencePlaceholder: "Аудитория, ниша, платформа",
  minimumS: "мин. · с",
  maximumS: "макс. · с",
  scoreProfileAria: "Профиль оценки",
  secondReview: "Повторная проверка шорт-листа · доп. запросы",
  authorizeStills: "Разрешить отправку выбранных кадров",
  disabledInEnv: "· отключено в .env",
  transcribeLocally: "Расшифровать локально",
  openTopDraft: "Открыть лучший черновик",
  originalSrt: "Исходный SRT",
  replaceCaptionsFromTranscript: "Заменить субтитры из расшифровки",
  replaceCaptionsConfirm: "Заменить правки субтитров текстом из расшифровки?",
  shortenMeasuredPauses: "Сократить найденные паузы",
  findWordsPlaceholder: "Поиск слов или моментов",
  lowConfidence: "Низкая уверенность · ",
  reviewEdit: "Открыть правку",
  downloadMp4: "Скачать MP4",
  excludedRanges: "Исключённые диапазоны · до 12 примеров",
  selectionRangeNote:
    "Диапазон выбора · {range} с · Сверьте актуальные правила перед одобрением.",
  offlineHeuristic: "Офлайн-эвристика {n}/100",
  geminiRubric: "Оценка Gemini {n}/100",
  unscored: "Без оценки",
  windowsSuffix: "{w} окон",
  reviewRangeBtn: "Проверить {a}–{b} с",
  variantBtn: "Вариант {i}",
  inShort: "Нач",
  outShort: "Кон",

  // Campaign panel
  campaignBatch: "Кампания и пакет",
  generic: "Общий профиль",
  activeCampaignAria: "Активная кампания",
  profileNamePlaceholder: "Название профиля",
  offerRefPlaceholder: "Ссылка на оффер",
  rulesChecked: "Правила проверены",
  minimumSeconds: "мин. секунд",
  maximumSeconds: "макс. секунд",
  eligibleAria: "Доступно: {platform}",
  copyAria: "Текст для {platform}",
  whopInstructions: "Условия Whop",
  originalInstructions: "Исходные инструкции · сохраняются локально в профиле",
  reviewExtractedRules: "Разобрать правила",
  suggestedFieldsNote:
    "Предложенные поля · проверьте каждое значение. Неуказанные настройки сохраняются.",
  manualReviewPrefix: "Ручная проверка · {line}",
  confirmProposedFields: "Подтвердить предложенные поля",
  useManualFields: "Заполнить вручную",
  confirmedStatusNote:
    "Проверьте поля и сохраните профиль, чтобы привязать его к проекту. Нераспознанные требования проверьте вручную.",
  automaticChecksNote:
    "Автопроверка: длительность, точные запрещённые фразы, субтитры, склейки, зум и пометка в тексте. Темы влияют на ранжирование. Смысл, правила участия, логотипы и требования к публикации проверяются вручную.",
  topicsLabel: "Предпочтительные темы",
  topicsPlaceholder: "камера, экспозиция, свет",
  excludedLabel: "Исключить точные фразы",
  excludedPlaceholder: "ставки, казино",
  disclosureLabel: "Пометка в тексте поста",
  disclosurePlaceholder: "#ad",
  rulesNotesLabel: "Дополнительные требования",
  rulesNotesPlaceholder:
    "Аудитория, допустимые источники, теги, ограничения, требования к кадру",
  createAndAttach: "Создать и привязать",
  updateSharedProfile: "Обновить общий профиль",
  saveCampaignConfirm: "Сохранить эти правила и привязать к проекту? ",
  saveCampaignShared:
    "Все проекты с этим общим профилем потребуют повторной проверки правил.",
  saveCampaignLocal: "Проверьте привязанные правила перед одобрением.",
  platformTextNote:
    "Текст для платформ · обязателен при заданной пометке. Сохраняется в этой версии. Публикация не выполняется.",
  includeDisclosureNote: "Добавьте в каждое заполненное поле · {d}",
  suggestCopyGemini: "Предложить текст (Gemini)",
  requesting: "Запрос…",
  suggestCopyConfirm:
    "Отправить текст субтитров этого клипа и данные кампании в Google Gemini? Бесплатный тариф может использоваться для улучшения сервисов. Черновики платформ будут заменены.",
  checkCurrentEdit: "Проверить текущую правку",
  exportSelected: "Экспорт выбранных ({n})",

  // Outcomes
  publicationOutcomes: "Результаты публикаций",
  exportField: "Экспорт",
  noCompletedExports: "Готовых экспортов пока нет",
  platformField: "Платформа",
  publishedField: "Дата публикации",
  campaignStatusField: "Статус в кампании",
  postUrlField: "URL публикации",
  recordObservation: "Сохранить запись",
  outcomesNote:
    "Пустые поля остаются неизвестными. Когорты носят описательный характер. Повторные записи могут смещать медианы.",
  history: "История",
  scoringProfiles: "Профили оценки",
  scoringProfilesNote:
    "Выберите сохранённую версию при анализе. Исходный профиль остаётся доступным.",
  sourceProfileAria: "Исходный профиль",
  profileNameAria: "Название профиля",
  threshold: "Порог",
  saveNewProfile: "Сохранить новый профиль",
  limitedSample: "· Малая выборка",
  medianViews: "Медиана просмотров",
  unknown: "неизвестно",

  // Rules checkboxes
  rule_captions: "Нужны субтитры",
  rule_no_cuts: "Без склеек",
  rule_no_zoom: "Без зума",
};

const catalogs: Record<Lang, Record<MessageKey, string>> = { en, ru };

type I18nCtx = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
};

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "ru") return saved;
  } catch {
    /* Storage unavailable */
  }
  return "en";
}

const Context = createContext<I18nCtx>({
  lang: "en",
  setLang: () => {},
  t: (key) => en[key],
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);

  const setLang = (next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* Storage unavailable */
    }
  };

  const t = (key: MessageKey, vars?: Record<string, string | number>) => {
    let text = catalogs[lang][key] ?? en[key];
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        text = text.replaceAll(`{${k}}`, String(v));
      }
    }
    return text;
  };

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = catalogs[lang].appTitle;
  }, [lang]);

  return (
    <Context.Provider value={{ lang, setLang, t }}>{children}</Context.Provider>
  );
}

export function useI18n() {
  return useContext(Context);
}

// Translate known renderer and checklist messages. Preserve free-form campaign text.
const reviewRu: Record<string, string> = {
  "Offline V4 · editorial points · verify context and campaign rules":
    "Локально V4 · редакторская оценка · проверьте контекст и правила кампании",
  "No strong structural matches. Try a manual range.":
    "Подходящих фрагментов нет. Попробуйте выбрать диапазон вручную.",
  "Check low-confidence words against the audio.":
    "Сверьте неуверенно распознанные слова со звуком.",
  "Verify a possible name or acronym.":
    "Проверьте возможное имя или аббревиатуру.",
  "Some words lack confidence evidence.": "Для части слов нет оценки точности.",
  "Check broken wording or repeated negation.":
    "Проверьте обрывки фраз и повторы, особенно отрицания.",
  "Check a possible reversal of meaning against the audio.":
    "Сверьте со звуком возможное изменение смысла на противоположный.",
  "Check the visible outcome and any unfinished screen text.":
    "Проверьте, виден ли результат и дописан ли текст на экране.",
  "Unreliable transcript or closing words":
    "Ненадёжная расшифровка или концовка",
  "Below editorial threshold": "Редакторская оценка ниже порога",
  "Excluded campaign phrase in transcript":
    "В расшифровке запрещённая кампанией фраза",
  "timed filler removed": "вводные слова пропущены по таймкодам",
  "visual hold": "добавлено время на просмотр результата",
  "premise followed by explanation": "за тезисом следует объяснение",
  "action setup": "подготовка к действию",
  "question-led opening": "вопрос в начале",
  "number or contrast in opening": "число или контраст в начале",
  "recurring opening topic": "возврат к начальной теме",
  "question followed by closing statement": "после вопроса следует утверждение",
  "linked practical steps": "связанные шаги",
  "linked conclusion": "вывод по теме",
  "practical closing cue": "совет в конце",
  "emphatic callback": "акцент на исходной теме",
  "above-median volume": "громкость выше медианы",
  "motion peak": "пик движения",
  "campaign phrase match": "совпадение с фразой кампании",
  "audience term match": "совпадение с интересами аудитории",
  opening: "начало",
  context: "контекст",
  information: "содержание",
  pacing: "темп",
  payoff: "развязка",
  engagement: "выразительность",
  reliability: "надёжность",
  relevance: "соответствие",
  contrast: "контраст",
  demonstration: "демонстрация",
  answer: "ответ",
  story: "история",
  education: "объяснение",
  reaction: "реакция",
  conclusion: "вывод",
  "Verify the opening, context, payoff and qualifications against the original.":
    "Сверьте начало, контекст, вывод и оговорки с оригиналом.",
  "Check for cut words, unintended silence, caption accuracy, framing and obscured content.":
    "Проверьте обрезанные слова, паузы, субтитры, кадрирование и перекрытия.",
  "High selection uncertainty. Review the surrounding source.":
    "Выбор неточный. Проверьте соседние фрагменты исходного видео.",
  "Check the exact headline for fidelity.": "Проверьте точность заголовка.",
  "Campaign changed. Save a new revision.":
    "Кампания изменилась. Сохраните новую версию.",
  "Outside campaign duration.":
    "Длина клипа не соответствует условиям кампании.",
  "Burned captions required.": "Нужны встроенные субтитры.",
  "Pause edits prohibited.": "Сокращать паузы запрещено.",
  "Zoom prohibited.": "Увеличение запрещено.",
  "Excluded campaign phrase in captions.":
    "В субтитрах есть запрещённая фраза.",
  "Excluded campaign phrase in headline.":
    "В заголовке есть запрещённая фраза.",
  "Excluded campaign phrase in platform copy.":
    "В описании есть запрещённая фраза.",
  "Add platform copy with the required disclosure.":
    "Добавьте описание с обязательным уведомлением.",
  "Check spoken content and visuals for excluded topics beyond literal caption matches.":
    "Проверьте речь и изображение на запрещённые темы, даже если их нет в субтитрах.",
  "Selection history missing. Recheck with source.":
    "История выбора недоступна. Сверьте клип с оригиналом.",
  "Review and add timed captions to this recommendation.":
    "Проверьте клип и добавьте субтитры с таймкодами.",
  "Check long or brief caption cues.":
    "Проверьте слишком длинные и короткие субтитры.",
  "Manual emphasis requires a retained crop frame.":
    "Для акцента нужен кадр с обрезкой, оставшийся после монтажа.",
  "Unstable tracking. Review the full-frame fallback.":
    "Отслеживание нестабильно. Проверьте вариант с полным кадром.",
  "Speech captions disabled by editor.": "Субтитры отключены в редакторе.",
};
export function reviewMessage(lang: Lang, text: string) {
  if (lang === "en") return text;
  return (
    reviewRu[text] ??
    text
      .replace(/^(\d+)% speech$/, "речь $1%")
      .replace(/^Check possible black frames at /, "Возможные чёрные кадры на ")
      .replace(
        /^Verify (\d+) low-confidence words in the original selection\.$/,
        "Проверьте слова с низкой точностью распознавания ($1).",
      )
      .replace(
        /^Overlaps approved version /,
        "Пересекается с одобренной версией ",
      )
      .replace(
        /^Missing disclosure in (\w+) copy\.$/,
        "В описании для $1 нет обязательного уведомления.",
      )
      .replace(
        /^(\w+) excluded by campaign\.$/,
        "Кампания запрещает публикацию на $1.",
      )
  );
}
