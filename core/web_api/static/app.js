"use strict";

const state = {
  conversationId: "",
  activeJobId: "",
  backgroundJobs: new Map(),
  chatNavigationSequence: 0,
  conversationListRequestSequence: 0,
  streamingText: "",
  busy: false,
  sendPending: false,
  files: [],
  streamMessage: null,
  websocket: null,
  reconnectDelay: 800,
  pollTimer: null,
  modelId: "",
  agentMode: "",
  agentModes: [],
  agentHealth: null,
  voiceEnabled: false,
  voiceRequiresInternet: false,
  speechBuffer: "",
  speechSynthesisChain: Promise.resolve(),
  speechPlaybackChain: Promise.resolve(),
  speechPendingPlayback: 0,
  speechAbortController: null,
  voicePreviewController: null,
  voicePreviewAudio: null,
  voicePreviewUrl: "",
  voicePreviewGeneration: 0,
  currentAudio: null,
  currentAudioStop: null,
  speechGeneration: 0,
  speechReceivedChunks: false,
  speechReceivedText: "",
  jarvisEnabled: false,
  jarvisMode: "idle",
  jarvisRenderer: null,
  jarvisAudioLevel: 0,
  jarvisOutputContext: null,
  jarvisOutputAnalyser: null,
  jarvisOutputSamples: null,
  jarvisMicrophoneOwned: false,
  jarvisConversation: false,
  jarvisResumeTimer: null,
  jarvisVoiceBefore: null,
  speechQueued: 0,
  jarvisAmbientGeneration: 0,
  jarvisAmbientPending: false,
  jarvisAmbientStream: null,
  jarvisAmbientContext: null,
  jarvisAmbientAnalyser: null,
  jarvisAmbientSamples: null,
  jarvisSuppressSpeechUntilNextTurn: false,
  voiceInputBargeIn: false,
  voiceInputBargeDetector: null,
  voiceInputInterrupted: false,
  activeView: "chat",
  productMode: "education",
  educationKind: "students",
  chatTitle: "Nova conversa",
  sidebarCollapsed: false,
  sidebarPreferences: {},
  sidebarModuleDraft: [],
  whatsappPollTimer: null,
  agendaItems: [],
  agendaVisible: false,
  agendaRefreshTimer: null,
  agendaDialogSequence: 0,
  agendaPage: {
    offset: 0, limit: 50, hasMore: false, filteredCount: null, metrics: null,
    loading: false, loaded: false, error: "", sequence: 0, controller: null,
    timer: null, legacy: false,
  },
  reminderItems: new Map(),
  reminderBeepTimer: null,
  audioContext: null,
  documentsVisible: false,
  documentItems: [],
  documentPage: 0,
  documentLoad: null,
  documentRecoveryEnabled: false,
  documentCompletionEnabled: false,
  documentRecoveryRequest: null,
  documentFiles: [],
  customersVisible: false,
  suppliersVisible: false,
  relationshipKind: "customers",
  relationshipItems: [],
  relationshipPage: {
    offset: 0, limit: 50, hasMore: false, filteredCount: null, metrics: null,
    loading: false, loaded: false, error: "", sequence: 0, controller: null,
    timer: null, pin: null, legacy: false,
  },
  relationshipDialogKind: "",
  relationshipDialogSequence: 0,
  relationshipAccessSuspended: false,
  inventoryVisible: false,
  inventoryItems: [],
  inventoryMovements: [],
  inventoryMode: "items",
  productsVisible: false,
  productItems: [],
  quotesVisible: false,
  quoteItems: [],
  quoteDialogSequence: 0,
  quoteLoadSequence: 0,
  quoteEditor: { rows: [], revision: null, user: null },
  reportsVisible: false,
  reportItems: [],
  casesVisible: false,
  caseItems: [],
  voiceInputRecording: false,
  voiceInputRequestPending: false,
  voiceInputGeneration: 0,
  voiceInputController: null,
  voiceInputBusy: false,
  voiceInputStream: null,
  voiceInputContext: null,
  voiceInputSource: null,
  voiceInputProcessor: null,
  voiceInputChunks: [],
  voiceInputTimer: null,
  voiceInputSpeechDetected: false,
  voiceInputSilenceStartedAt: 0,
  voiceInputTurn: null,
  // Work Mode
  workMode: localStorage.getItem("celsius-work-mode") === "true",
  workApprovalMode: "ask",
  workAccessModules: [],
  workAvailableModules: [],
  workModuleRequestSequence: 0,
  workAgents: [],
  workActivity: [],
  // Agent activity stays compact until the user explicitly opens it.
  workActivityExpanded: true,
  workStartedAt: 0,
  workTaskId: "",
  workTask: null,
  // Auth & Admin
  // Access credentials persist only in HttpOnly cookies. Keep the optional
  // bearer token in memory for API clients that return one after login.
  authToken: "",
  refreshPromise: null,
  currentUser: null,
  adminVisible: false,
  adminStats: null,
  adminUsers: [],
  notificationsVisible: false,
  notificationItems: [],
  notificationCount: 0,
};

const elements = {
  body: document.body,
  sidebar: document.querySelector("#sidebar"),
  backdrop: document.querySelector("#sidebar-backdrop"),
  menuButton: document.querySelector("#menu-button"),
  sidebarClose: document.querySelector("#sidebar-close"),
  sidebarCollapse: document.querySelector("#sidebar-collapse"),
  newChat: document.querySelector("#new-chat"),
  chatButton: document.querySelector("#chat-button"),
  educationView: document.querySelector("#education-view"),
  educationNavGroup: document.querySelector("#education-nav-group"),
  educationNavItems: [...document.querySelectorAll("[data-education-kind]")],
  sidebarModuleLabel: document.querySelector("#sidebar-module-label"),
  agendaButton: document.querySelector("#agenda-button"),
  documentsButton: document.querySelector("#documents-button"),
  customersButton: document.querySelector("#customers-button"),
  suppliersButton: document.querySelector("#suppliers-button"),
  inventoryButton: document.querySelector("#inventory-button"),
  productsButton: document.querySelector("#products-button"),
  quotesButton: document.querySelector("#quotes-button"),
  reportsButton: document.querySelector("#reports-button"),
  casesButton: document.querySelector("#cases-button"),
  refreshConversations: document.querySelector("#refresh-conversations"),
  memoryButton: document.querySelector("#memory-button"),
  memoryDialog: document.querySelector("#memory-dialog"),
  memoryClose: document.querySelector("#memory-close"),
  memoryForm: document.querySelector("#memory-form"),
  memoryInput: document.querySelector("#memory-input"),
  memoryList: document.querySelector("#memory-list"),
  memoryCount: document.querySelector("#memory-count"),
  conversationList: document.querySelector("#conversation-list"),
  conversationTitle: document.querySelector("#conversation-title"),
  companyLabel: document.querySelector("#company-label"),
  chatStage: document.querySelector("#chat-stage"),
  composerBand: document.querySelector("#composer-band"),
  messages: document.querySelector("#messages"),
  emptyState: document.querySelector("#empty-state"),
  emptySubtitle: document.querySelector("#empty-subtitle"),
  scrollLatest: document.querySelector("#scroll-latest"),
  localState: document.querySelector("#local-state"),
  themeButtons: [...document.querySelectorAll("[data-theme-option]")],
  mobilePairButton: document.querySelector("#mobile-pair-button"),
  mobilePairDialog: document.querySelector("#mobile-pair-dialog"),
  mobilePairClose: document.querySelector("#mobile-pair-close"),
  mobilePairDone: document.querySelector("#mobile-pair-done"),
  mobilePairCopy: document.querySelector("#mobile-pair-copy"),
  mobilePairQr: document.querySelector("#mobile-pair-qr"),
  mobilePairLink: document.querySelector("#mobile-pair-link"),
  mobilePairStatus: document.querySelector("#mobile-pair-status"),
  mobilePairNote: document.querySelector("#mobile-pair-note"),
  composer: document.querySelector("#composer"),
  input: document.querySelector("#message-input"),
  sendButton: document.querySelector("#send-button"),
  voiceInputButton: document.querySelector("#voice-input-button"),
  voiceInputStatus: document.querySelector("#voice-input-status"),
  composerDefaultNote: document.querySelector("#composer-default-note"),
  attachButton: document.querySelector("#attach-button"),
  fileInput: document.querySelector("#file-input"),
  attachmentList: document.querySelector("#attachment-list"),
  modelSelect: document.querySelector("#model-select"),
  reasoningEffort: document.querySelector("#reasoning-effort"),
  modeSelect: document.querySelector("#mode-select"),
  modeHealth: document.querySelector("#mode-health"),
  workModeToggle: document.querySelector("#work-mode-toggle"),
  workAutonomy: document.querySelector("#work-autonomy"),
  workAutonomyCurrent: document.querySelector("#work-autonomy-current"),
  workAutonomyCount: document.querySelector("#work-autonomy-count"),
  workAutonomyMode: document.querySelector("#work-autonomy-mode"),
  workAutonomyDescription: document.querySelector("#work-autonomy-description"),
  workAutonomyModules: document.querySelector("#work-autonomy-modules"),
  workAutonomyRevoke: document.querySelector("#work-autonomy-revoke"),
  workIndicator: document.querySelector("#work-indicator"),
  workActivity: document.querySelector("#work-activity"),
  workActivityLabel: document.querySelector("#work-activity-label"),
  workActivitySummary: document.querySelector("#work-activity-summary"),
  workActivityToggle: document.querySelector("#work-activity-toggle"),
  workApprovalNotice: document.querySelector("#work-approval-notice"),
  workAgentList: document.querySelector("#work-agent-list"),
  workTimeline: document.querySelector("#work-timeline"),
  workStop: document.querySelector("#work-stop"),
  workDetailsButton: document.querySelector("#work-details-button"),
  workDetails: document.querySelector("#work-details"),
  workDetailsStatus: document.querySelector("#work-details-status"),
  workDetailsObjective: document.querySelector("#work-details-objective"),
  workDetailsPlan: document.querySelector("#work-details-plan"),
  workDetailsSteps: document.querySelector("#work-details-steps"),
  workDetailsArtifacts: document.querySelector("#work-details-artifacts"),
  workDetailsResult: document.querySelector("#work-details-result"),
  voiceToggle: document.querySelector("#voice-toggle"),
  jarvisToggle: document.querySelector("#jarvis-toggle"),
  jarvisVisual: document.querySelector("#jarvis-visual"),
  jarvisCanvas: document.querySelector("#jarvis-canvas"),
  jarvisStatus: document.querySelector("#jarvis-status"),
  jarvisControls: document.querySelector("#jarvis-controls"),
  jarvisSound: document.querySelector("#jarvis-sound"),
  jarvisMicrophone: document.querySelector("#jarvis-microphone"),
  jarvisSpeaker: document.querySelector("#jarvis-speaker"),
  jarvisInterrupt: document.querySelector("#jarvis-interrupt"),
  jarvisHint: document.querySelector("#jarvis-hint"),
  agendaView: document.querySelector("#agenda-view"),
  agendaSummary: document.querySelector("#agenda-summary"),
  agendaList: document.querySelector("#agenda-list"),
  agendaEmpty: document.querySelector("#agenda-empty"),
  agendaRefresh: document.querySelector("#agenda-refresh"),
  agendaAdd: document.querySelector("#agenda-add"),
  agendaSearch: document.querySelector("#agenda-search"),
  agendaStatusFilter: document.querySelector("#agenda-status-filter"),
  agendaPrevious: document.querySelector("#agenda-previous"),
  agendaNext: document.querySelector("#agenda-next"),
  agendaPageLabel: document.querySelector("#agenda-page-label"),
  agendaCancelRead: document.querySelector("#agenda-cancel-read"),
  agendaDialog: document.querySelector("#agenda-dialog"),
  agendaForm: document.querySelector("#agenda-form"),
  agendaDialogTitle: document.querySelector("#agenda-dialog-title"),
  agendaClose: document.querySelector("#agenda-close"),
  agendaCancel: document.querySelector("#agenda-cancel"),
  agendaSave: document.querySelector("#agenda-save"),
  agendaId: document.querySelector("#agenda-id"),
  agendaTitle: document.querySelector("#agenda-title"),
  agendaType: document.querySelector("#agenda-type"),
  agendaStartsAt: document.querySelector("#agenda-starts-at"),
  agendaCustomer: document.querySelector("#agenda-customer"),
  agendaResponsible: document.querySelector("#agenda-responsible"),
  agendaLocation: document.querySelector("#agenda-location"),
  agendaReminder: document.querySelector("#agenda-reminder"),
  agendaStatus: document.querySelector("#agenda-status"),
  agendaNotes: document.querySelector("#agenda-notes"),
  agendaAlert: document.querySelector("#agenda-alert"),
  agendaAlertList: document.querySelector("#agenda-alert-list"),
  agendaAlertDismiss: document.querySelector("#agenda-alert-dismiss"),
  documentsView: document.querySelector("#documents-view"),
  documentsSummary: document.querySelector("#documents-summary"),
  documentsTotal: document.querySelector("#documents-total"),
  documentsIndexed: document.querySelector("#documents-indexed"),
  documentsProcessing: document.querySelector("#documents-processing"),
  documentsChunks: document.querySelector("#documents-chunks"),
  documentsRefresh: document.querySelector("#documents-refresh"),
  documentsAdd: document.querySelector("#documents-add"),
  documentsFilter: document.querySelector("#documents-filter"),
  documentsStatusFilter: document.querySelector("#documents-status-filter"),
  documentsUnavailableNote: document.querySelector("#documents-unavailable-note"),
  documentsUnavailableCount: document.querySelector("#documents-unavailable-count"),
  documentsShowUnavailable: document.querySelector("#documents-show-unavailable"),
  documentsList: document.querySelector("#documents-list"),
  documentsPagination: document.querySelector("#documents-pagination"),
  documentsPageLabel: document.querySelector("#documents-page-label"),
  documentsPrevious: document.querySelector("#documents-previous"),
  documentsNext: document.querySelector("#documents-next"),
  documentsEmpty: document.querySelector("#documents-empty"),
  knowledgeSearchForm: document.querySelector("#knowledge-search-form"),
  knowledgeSearchInput: document.querySelector("#knowledge-search-input"),
  knowledgeSearchButton: document.querySelector("#knowledge-search-button"),
  knowledgeResults: document.querySelector("#knowledge-results"),
  knowledgeResultsList: document.querySelector("#knowledge-results-list"),
  knowledgeResultsClose: document.querySelector("#knowledge-results-close"),
  documentsDialog: document.querySelector("#documents-dialog"),
  documentsForm: document.querySelector("#documents-form"),
  documentsClose: document.querySelector("#documents-close"),
  documentsCancel: document.querySelector("#documents-cancel"),
  documentsUpload: document.querySelector("#documents-upload"),
  documentsFiles: document.querySelector("#documents-files"),
  documentDropzone: document.querySelector("#document-dropzone"),
  selectedDocumentList: document.querySelector("#selected-document-list"),
  documentsType: document.querySelector("#documents-type"),
  documentsCategory: document.querySelector("#documents-category"),
  documentsOrigin: document.querySelector("#documents-origin"),
  documentsResponsible: document.querySelector("#documents-responsible"),
  relationshipsView: document.querySelector("#relationships-view"),
  relationshipsHeading: document.querySelector("#relationships-heading"),
  relationshipsSummary: document.querySelector("#relationships-summary"),
  relationshipsRefresh: document.querySelector("#relationships-refresh"),
  relationshipsAdd: document.querySelector("#relationships-add"),
  relationshipsTotal: document.querySelector("#relationships-total"),
  relationshipsActive: document.querySelector("#relationships-active"),
  relationshipsContactable: document.querySelector("#relationships-contactable"),
  relationshipsProfiled: document.querySelector("#relationships-profiled"),
  relationshipsProfiledLabel: document.querySelector("#relationships-profiled-label"),
  relationshipsFilter: document.querySelector("#relationships-filter"),
  relationshipsStatusFilter: document.querySelector("#relationships-status-filter"),
  relationshipsProfileHeading: document.querySelector("#relationships-profile-heading"),
  relationshipsList: document.querySelector("#relationships-list"),
  relationshipsEmpty: document.querySelector("#relationships-empty"),
  relationshipsPrevious: document.querySelector("#relationships-previous"),
  relationshipsNext: document.querySelector("#relationships-next"),
  relationshipsPageLabel: document.querySelector("#relationships-page-label"),
  relationshipsCancelRead: document.querySelector("#relationships-cancel-read"),
  relationshipDialog: document.querySelector("#relationship-dialog"),
  relationshipForm: document.querySelector("#relationship-form"),
  relationshipDialogTitle: document.querySelector("#relationship-dialog-title"),
  relationshipDialogSubtitle: document.querySelector("#relationship-dialog-subtitle"),
  relationshipClose: document.querySelector("#relationship-close"),
  relationshipCancel: document.querySelector("#relationship-cancel"),
  relationshipSave: document.querySelector("#relationship-save"),
  relationshipId: document.querySelector("#relationship-id"),
  relationshipName: document.querySelector("#relationship-name"),
  relationshipDocument: document.querySelector("#relationship-document"),
  relationshipStatus: document.querySelector("#relationship-status"),
  relationshipContact: document.querySelector("#relationship-contact"),
  relationshipPhone: document.querySelector("#relationship-phone"),
  relationshipEmail: document.querySelector("#relationship-email"),
  relationshipCustomerType: document.querySelector("#relationship-customer-type"),
  relationshipSegment: document.querySelector("#relationship-segment"),
  relationshipResponsible: document.querySelector("#relationship-responsible"),
  relationshipAddress: document.querySelector("#relationship-address"),
  relationshipCategory: document.querySelector("#relationship-category"),
  relationshipLeadTime: document.querySelector("#relationship-lead-time"),
  relationshipProducts: document.querySelector("#relationship-products"),
  relationshipPaymentTerms: document.querySelector("#relationship-payment-terms"),
  relationshipNotes: document.querySelector("#relationship-notes"),
  inventoryView: document.querySelector("#inventory-view"),
  inventorySummary: document.querySelector("#inventory-summary"),
  inventoryRefresh: document.querySelector("#inventory-refresh"),
  inventoryAdd: document.querySelector("#inventory-add"),
  inventoryTotal: document.querySelector("#inventory-total"),
  inventoryUnits: document.querySelector("#inventory-units"),
  inventoryCritical: document.querySelector("#inventory-critical"),
  inventoryCategories: document.querySelector("#inventory-categories"),
  inventoryItemsTab: document.querySelector("#inventory-items-tab"),
  inventoryMovementsTab: document.querySelector("#inventory-movements-tab"),
  inventoryItemsPanel: document.querySelector("#inventory-items-panel"),
  inventoryMovementsPanel: document.querySelector("#inventory-movements-panel"),
  inventoryFilter: document.querySelector("#inventory-filter"),
  inventoryHealthFilter: document.querySelector("#inventory-health-filter"),
  inventoryList: document.querySelector("#inventory-list"),
  inventoryEmpty: document.querySelector("#inventory-empty"),
  inventoryMovementsList: document.querySelector("#inventory-movements-list"),
  inventoryMovementsEmpty: document.querySelector("#inventory-movements-empty"),
  inventoryDialog: document.querySelector("#inventory-dialog"),
  inventoryForm: document.querySelector("#inventory-form"),
  inventoryDialogTitle: document.querySelector("#inventory-dialog-title"),
  inventoryClose: document.querySelector("#inventory-close"),
  inventoryCancel: document.querySelector("#inventory-cancel"),
  inventorySave: document.querySelector("#inventory-save"),
  inventoryId: document.querySelector("#inventory-id"),
  inventoryName: document.querySelector("#inventory-name"),
  inventoryCategory: document.querySelector("#inventory-category"),
  inventoryQuantityField: document.querySelector("#inventory-quantity-field"),
  inventoryQuantity: document.querySelector("#inventory-quantity"),
  inventoryMinimum: document.querySelector("#inventory-minimum"),
  inventoryMaximum: document.querySelector("#inventory-maximum"),
  inventoryLocation: document.querySelector("#inventory-location"),
  movementDialog: document.querySelector("#movement-dialog"),
  movementForm: document.querySelector("#movement-form"),
  movementDialogTitle: document.querySelector("#movement-dialog-title"),
  movementItemName: document.querySelector("#movement-item-name"),
  movementClose: document.querySelector("#movement-close"),
  movementCancel: document.querySelector("#movement-cancel"),
  movementSave: document.querySelector("#movement-save"),
  movementItemId: document.querySelector("#movement-item-id"),
  movementType: document.querySelector("#movement-type"),
  movementQuantity: document.querySelector("#movement-quantity"),
  productsView: document.querySelector("#products-view"),
  productsSummary: document.querySelector("#products-summary"),
  productsRefresh: document.querySelector("#products-refresh"),
  productsAdd: document.querySelector("#products-add"),
  productsTotal: document.querySelector("#products-total"),
  productsActive: document.querySelector("#products-active"),
  productsProducts: document.querySelector("#products-products"),
  productsServices: document.querySelector("#products-services"),
  productsMargin: document.querySelector("#products-margin"),
  productsFilter: document.querySelector("#products-filter"),
  productsTypeFilter: document.querySelector("#products-type-filter"),
  productsStatusFilter: document.querySelector("#products-status-filter"),
  productsList: document.querySelector("#products-list"),
  productsEmpty: document.querySelector("#products-empty"),
  productDialog: document.querySelector("#product-dialog"),
  productForm: document.querySelector("#product-form"),
  productDialogTitle: document.querySelector("#product-dialog-title"),
  productClose: document.querySelector("#product-close"),
  productCancel: document.querySelector("#product-cancel"),
  productSave: document.querySelector("#product-save"),
  productId: document.querySelector("#product-id"),
  productCode: document.querySelector("#product-code"),
  productType: document.querySelector("#product-type"),
  productName: document.querySelector("#product-name"),
  productCategory: document.querySelector("#product-category"),
  productUnit: document.querySelector("#product-unit"),
  productPrice: document.querySelector("#product-price"),
  productCost: document.querySelector("#product-cost"),
  productDefaultSupplier: document.querySelector("#product-default-supplier"),
  productStatus: document.querySelector("#product-status"),
  productNotes: document.querySelector("#product-notes"),
  quotesView: document.querySelector("#quotes-view"),
  quotesSummary: document.querySelector("#quotes-summary"),
  quotesRefresh: document.querySelector("#quotes-refresh"),
  quotesAdd: document.querySelector("#quotes-add"),
  retentionOpen: document.querySelector("#quotes-retention"),
  retentionDialog: document.querySelector("#retention-dialog"),
  retentionForm: document.querySelector("#retention-form"),
  retentionDays: document.querySelector("#retention-days"),
  retentionDuplicates: document.querySelector("#retention-duplicates"),
  retentionSubmit: document.querySelector("#retention-submit"),
  retentionClose: document.querySelector("#retention-close"),
  retentionStatus: document.querySelector("#retention-status"),
  retentionResults: document.querySelector("#retention-results"),
  retentionPrev: document.querySelector("#retention-prev"),
  retentionNext: document.querySelector("#retention-next"),
  retentionPage: document.querySelector("#retention-page"),
  quotesTotal: document.querySelector("#quotes-total"),
  quotesSent: document.querySelector("#quotes-sent"),
  quotesApproved: document.querySelector("#quotes-approved"),
  quotesValue: document.querySelector("#quotes-value"),
  quotesFilter: document.querySelector("#quotes-filter"),
  quotesStatusFilter: document.querySelector("#quotes-status-filter"),
  quotesList: document.querySelector("#quotes-list"),
  quotesEmpty: document.querySelector("#quotes-empty"),
  quoteDialog: document.querySelector("#quote-dialog"),
  quoteForm: document.querySelector("#quote-form"),
  quoteDialogTitle: document.querySelector("#quote-dialog-title"),
  quoteClose: document.querySelector("#quote-close"),
  quoteCancel: document.querySelector("#quote-cancel"),
  quoteSave: document.querySelector("#quote-save"),
  quoteId: document.querySelector("#quote-id"),
  quoteNumber: document.querySelector("#quote-number"),
  quoteTitle: document.querySelector("#quote-title"),
  quoteCustomer: document.querySelector("#quote-customer"),
  quoteValidUntil: document.querySelector("#quote-valid-until"),
  quoteValue: document.querySelector("#quote-value"),
  quoteMargin: document.querySelector("#quote-margin"),
  quoteResponsible: document.querySelector("#quote-responsible"),
  quoteStatus: document.querySelector("#quote-status"),
  quoteItems: document.querySelector("#quote-items"),
  quoteStructured: document.querySelector("#quote-structured"),
  quoteLinesPanel: document.querySelector("#quote-lines-panel"),
  quoteLinesList: document.querySelector("#quote-lines-list"),
  quoteAddLine: document.querySelector("#quote-add-line"),
  quoteCalculatedTotal: document.querySelector("#quote-calculated-total"),
  quoteLinesError: document.querySelector("#quote-lines-error"),
  quoteNotes: document.querySelector("#quote-notes"),
  reportsView: document.querySelector("#reports-view"),
  reportsSummary: document.querySelector("#reports-summary"),
  reportsRefresh: document.querySelector("#reports-refresh"),
  reportsAdd: document.querySelector("#reports-add"),
  reportsTotal: document.querySelector("#reports-total"),
  reportsGenerated: document.querySelector("#reports-generated"),
  reportsPdf: document.querySelector("#reports-pdf"),
  reportsSources: document.querySelector("#reports-sources"),
  reportsFilter: document.querySelector("#reports-filter"),
  reportsFormatFilter: document.querySelector("#reports-format-filter"),
  reportsList: document.querySelector("#reports-list"),
  reportsEmpty: document.querySelector("#reports-empty"),
  reportDialog: document.querySelector("#report-dialog"),
  reportForm: document.querySelector("#report-form"),
  reportClose: document.querySelector("#report-close"),
  reportCancel: document.querySelector("#report-cancel"),
  reportGenerate: document.querySelector("#report-generate"),
  reportTitle: document.querySelector("#report-title"),
  reportType: document.querySelector("#report-type"),
  reportPeriod: document.querySelector("#report-period"),
  reportSource: document.querySelector("#report-source"),
  reportIndicator: document.querySelector("#report-indicator"),
  reportPeriodicity: document.querySelector("#report-periodicity"),
  reportResponsible: document.querySelector("#report-responsible"),
  reportFormat: document.querySelector("#report-format"),
  reportNotes: document.querySelector("#report-notes"),
  casesView: document.querySelector("#cases-view"),
  casesSummary: document.querySelector("#cases-summary"),
  casesRefresh: document.querySelector("#cases-refresh"),
  casesAdd: document.querySelector("#cases-add"),
  casesTotal: document.querySelector("#cases-total"),
  casesOpen: document.querySelector("#cases-open"),
  casesDue: document.querySelector("#cases-due"),
  casesOverdue: document.querySelector("#cases-overdue"),
  casesFilter: document.querySelector("#cases-filter"),
  casesPriorityFilter: document.querySelector("#cases-priority-filter"),
  casesDeadlineFilter: document.querySelector("#cases-deadline-filter"),
  casesList: document.querySelector("#cases-list"),
  casesEmpty: document.querySelector("#cases-empty"),
  caseDialog: document.querySelector("#case-dialog"),
  caseForm: document.querySelector("#case-form"),
  caseDialogTitle: document.querySelector("#case-dialog-title"),
  caseClose: document.querySelector("#case-close"),
  caseCancel: document.querySelector("#case-cancel"),
  caseSave: document.querySelector("#case-save"),
  caseId: document.querySelector("#case-id"),
  caseTitle: document.querySelector("#case-title"),
  caseCustomer: document.querySelector("#case-customer"),
  caseType: document.querySelector("#case-type"),
  caseDeadline: document.querySelector("#case-deadline"),
  casePriority: document.querySelector("#case-priority"),
  caseResponsible: document.querySelector("#case-responsible"),
  caseStatus: document.querySelector("#case-status"),
  caseNextStep: document.querySelector("#case-next-step"),
  caseNotes: document.querySelector("#case-notes"),
  toastRegion: document.querySelector("#toast-region"),
  themeColor: document.querySelector('meta[name="theme-color"]'),
  loginScreen: document.querySelector("#login-screen"),
  appShell: document.querySelector("#app-shell"),
  loginForm: document.querySelector("#login-form"),
  loginEmail: document.querySelector("#login-email"),
  loginPassword: document.querySelector("#login-password"),
  loginError: document.querySelector("#login-error"),
  registerForm: document.querySelector("#register-form"),
  registerName: document.querySelector("#register-name"),
  registerEmail: document.querySelector("#register-email"),
  registerPassword: document.querySelector("#register-password"),
  registerError: document.querySelector("#register-error"),
  showRegister: document.querySelector("#show-register"),
  showLogin: document.querySelector("#show-login"),
  adminButton: document.querySelector("#admin-button"),
  adminView: document.querySelector("#admin-view"),
  adminSummary: document.querySelector("#admin-summary"),
  adminRefresh: document.querySelector("#admin-refresh"),
  adminUsers: document.querySelector("#admin-users"),
  adminConversations: document.querySelector("#admin-conversations"),
  adminMessages: document.querySelector("#admin-messages"),
  adminStorage: document.querySelector("#admin-storage"),
  adminUserList: document.querySelector("#admin-user-list"),
  adminActivityList: document.querySelector("#admin-activity-list"),
  adminHealth: document.querySelector("#admin-health"),
  adminDecisionEnabled: document.querySelector("#decision-enabled"),
  adminDecisionOutcomes: document.querySelector("#decision-outcomes"),
  adminDecisionFallbacks: document.querySelector("#decision-fallbacks"),
  adminDecisionRequests: document.querySelector("#decision-requests"),
  adminDecisionLatency: document.querySelector("#decision-latency"),
  adminDecisionKinds: document.querySelector("#admin-decision-kinds"),
  adminAddUser: document.querySelector("#admin-add-user"),
  adminUsersList: document.querySelector("#admin-users-list"),
  notificationBell: document.querySelector("#notification-bell"),
  notificationBadge: document.querySelector("#notification-badge"),
  notificationsPanel: document.querySelector("#notifications-panel"),
  notificationsRefresh: document.querySelector("#notifications-refresh"),
  notificationsMarkAll: document.querySelector("#notifications-mark-all"),
  notificationsClose: document.querySelector("#notifications-close"),
  notificationsList: document.querySelector("#notifications-list"),
  notificationsEmpty: document.querySelector("#notifications-empty"),
  userMenu: document.querySelector("#user-menu"),
  userAvatarBtn: document.querySelector("#user-avatar-btn"),
  userDisplayName: document.querySelector("#user-display-name"),
  userRoleBadge: document.querySelector("#user-role-badge"),
  userDropdown: document.querySelector("#user-dropdown"),
  userProfileBtn: document.querySelector("#user-profile-btn"),
  userLogoutBtn: document.querySelector("#user-logout-btn"),
  profileDialog: document.querySelector("#profile-dialog"),
  profileClose: document.querySelector("#profile-close"),
  profileForm: document.querySelector("#profile-form"),
  profileDisplayName: document.querySelector("#profile-display-name"),
  profileDisplayLabel: document.querySelector("#profile-display-label"),
  profileEmail: document.querySelector("#profile-email"),
  profileRole: document.querySelector("#profile-role"),
  profileError: document.querySelector("#profile-error"),
  profileSave: document.querySelector("#profile-save"),
  profilePasswordForm: document.querySelector("#profile-password-form"),
  profileOldPassword: document.querySelector("#profile-old-password"),
  profileNewPassword: document.querySelector("#profile-new-password"),
  profilePasswordConfirm: document.querySelector("#profile-password-confirm"),
  profilePasswordError: document.querySelector("#profile-password-error"),
  profilePasswordSave: document.querySelector("#profile-password-save"),
  profileDialog: document.querySelector("#profile-dialog"),
  profileClose: document.querySelector("#profile-close"),
  settingsBtn: document.querySelector("#settings-btn"),
  settingsDialog: document.querySelector("#settings-dialog"),
  settingsClose: document.querySelector("#settings-close"),
  settingsForm: document.querySelector("#settings-form"),
  settingsUserName: document.querySelector("#settings-user-name"),
  settingsCompanyName: document.querySelector("#settings-company-name"),
  settingsCompanySector: document.querySelector("#settings-company-sector"),
  settingsCompanySize: document.querySelector("#settings-company-size"),
  settingsCompanyDescription: document.querySelector("#settings-company-description"),
  settingsUserRole: document.querySelector("#settings-user-role"),
  settingsPreferredTone: document.querySelector("#settings-preferred-tone"),
  settingsTimezone: document.querySelector("#settings-timezone"),
  settingsBusinessContext: document.querySelector("#settings-business-context"),
  settingsMainNeeds: document.querySelector("#settings-main-needs"),
  settingsOffline: document.querySelector("#settings-offline"),
  settingsResponseMode: document.querySelector("#settings-response-mode"),
  settingsResponseDetail: document.querySelector("#settings-response-detail"),
  settingsResponseTemperature: document.querySelector("#settings-response-temperature"),
  settingsResponseTopP: document.querySelector("#settings-response-top-p"),
  settingsVoiceEnabled: document.querySelector("#settings-voice-enabled"),
  settingsVoiceProfile: document.querySelector("#settings-voice-profile"),
  settingsVoice: document.querySelector("#settings-voice"),
  settingsVoiceRate: document.querySelector("#settings-voice-rate"),
  settingsVoicePitch: document.querySelector("#settings-voice-pitch"),
  settingsVoiceVolume: document.querySelector("#settings-voice-volume"),
  "settingsMobileEnabled": document.querySelector("#settings-mobile-enabled"),
  "settingsMobileLAN": document.querySelector("#settings-mobile-lan"),
  "settingsMobileVoice": document.querySelector("#settings-mobile-voice"),
  "settingsMobileHTTPS": document.querySelector("#settings-mobile-https"),
  "settingsMobilePort": document.querySelector("#settings-mobile-port"),
  "settingsMobileToken": document.querySelector("#settings-mobile-token"),
  "settingsNotificationsEnabled": document.querySelector("#settings-notifications-enabled"),
  "settingsNotificationsExternal": document.querySelector("#settings-notifications-external"),
  "settingsNotificationsConfirmation": document.querySelector("#settings-notifications-confirmation"),
  "settingsNotificationChannel": document.querySelector("#settings-notification-channel"),
  "settingsWhatsAppProvider": document.querySelector("#settings-whatsapp-provider"),
  "settingsWhatsAppPhoneId": document.querySelector("#settings-whatsapp-phone-id"),
  "settingsWhatsAppTokenEnv": document.querySelector("#settings-whatsapp-token-env"),
  "settingsEmailProvider": document.querySelector("#settings-email-provider"),
  "settingsEmailFrom": document.querySelector("#settings-email-from"),
  "settingsSmsProvider": document.querySelector("#settings-sms-provider"),
  "settingsSmsSender": document.querySelector("#settings-sms-sender"),
  "settingsAllowedRoots": document.querySelector("#settings-allowed-roots"),
  "settingsModulesGrid": document.querySelector("#settings-modules-grid"),
  "settingsSave": document.querySelector("#settings-save"),
  "settingsCancel": document.querySelector("#settings-cancel"),
  "settingsSuggestModules": document.querySelector("#settings-suggest-modules"),
  "settingsStorageInfo": document.querySelector("#settings-storage-info"),
  "settingsProductMode": document.querySelector("#settings-product-mode"),
  "settingsProductModeApply": document.querySelector("#settings-product-mode-apply"),
  profileSave: document.querySelector("#profile-save"),
  profilePasswordForm: document.querySelector("#profile-password-form"),
  profileOldPassword: document.querySelector("#profile-old-password"),
  profileNewPassword: document.querySelector("#profile-new-password"),
  profilePasswordConfirm: document.querySelector("#profile-password-confirm"),
  profilePasswordError: document.querySelector("#profile-password-error"),
  profilePasswordSave: document.querySelector("#profile-password-save"),
};

const svg = {
  message: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/></svg>',
  file: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>',
  close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>',
  edit: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>',
  trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2M19 6l-1 15H6L5 6M10 11v6M14 11v6"/></svg>',
  download: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></svg>',
  history: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7M3 3v5h5M12 7v5l3 2"/></svg>',
  reindex: '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3M20 5v4M15 17h6v-6M20 17a8 8 0 0 1-14 2"/></svg>',
  plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  minus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg>',
};

async function refreshAccessSession() {
  if (state.refreshPromise) return state.refreshPromise;
  state.refreshPromise = fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  }).then(async (response) => {
    if (!response.ok) return false;
    const data = await response.json();
    state.authToken = data.access_token || "";
    return true;
  }).catch(() => false).finally(() => {
    state.refreshPromise = null;
  });
  return state.refreshPromise;
}

async function api(path, options = {}) {
  const { json, retryAuth = true, ...fetchOptions } = options;
  const headers = new Headers(fetchOptions.headers || {});
  if (state.authToken) {
    headers.set("Authorization", `Bearer ${state.authToken}`);
  }
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    fetchOptions.body = JSON.stringify(json);
  }
  const response = await fetch(`/api/v1${path}`, { ...fetchOptions, headers });
  let data = {};
  try {
    data = await response.json();
  } catch (_error) {
    data = {};
  }
  if (!response.ok) {
    const mayRefresh = !["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"].includes(path);
    if (response.status === 401 && retryAuth && mayRefresh && await refreshAccessSession()) {
      return api(path, { ...options, retryAuth: false });
    }
    if (response.status === 401 && mayRefresh) showLoginScreen();
    const error = new Error(data.error || data.detail || `Erro HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function authHeaders(extra = {}) {
  const headers = new Headers(extra);
  if (state.authToken) headers.set("Authorization", `Bearer ${state.authToken}`);
  return headers;
}

async function apiBinary(path, options = {}) {
  const { json, retryAuth = true, ...fetchOptions } = options;
  const headers = new Headers(fetchOptions.headers || {});
  if (state.authToken) {
    headers.set("Authorization", `Bearer ${state.authToken}`);
  }
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    fetchOptions.body = JSON.stringify(json);
  }
  const response = await fetch(`/api/v1${path}`, { ...fetchOptions, headers });
  if (response.status === 401 && retryAuth && await refreshAccessSession()) {
    return apiBinary(path, { ...options, retryAuth: false });
  }
  if (!response.ok) {
    let message = `Erro HTTP ${response.status}`;
    try {
      const data = await response.json();
      message = data.error || data.detail || message;
    } catch (_error) {
      // Keep the HTTP fallback when the server did not return JSON.
    }
    throw new Error(message);
  }
  return response.blob();
}

function setTheme(theme) {
  if (window.CelsiusAppearance) {
    window.CelsiusAppearance.setLegacyTheme(theme);
    return;
  }
  const value = ["light", "dark", "orange", "green"].includes(theme) ? theme : "light";
  elements.body.dataset.theme = value;
  elements.themeButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.themeOption === value));
  });
  const themeColors = { light: "#f6f7fd", dark: "#0c111d", orange: "#fffaf5", green: "#f7fdfa" };
  elements.themeColor.setAttribute("content", themeColors[value]);
  localStorage.setItem("celsius-theme-v2", value);
}

async function openMobilePairing() {
  elements.mobilePairDialog.showModal();
  elements.mobilePairStatus.textContent = "Preparando QR Code...";
  elements.mobilePairNote.textContent = "";
  elements.mobilePairLink.textContent = "";
  elements.mobilePairQr.hidden = true;
  try {
    const data = await api("/mobile/pairing");
    elements.mobilePairLink.href = data.url;
    elements.mobilePairLink.textContent = data.url;
    elements.mobilePairQr.src = data.qr_code || "";
    elements.mobilePairQr.hidden = !data.qr_code;
    elements.mobilePairStatus.textContent = data.lan_access_enabled
      ? "QR Code pronto para o modo de voz"
      : "Acesso pela rede ainda nao esta ativo";
    const fingerprint = data.certificate_fingerprint
      ? ` Certificado SHA-256: ${data.certificate_fingerprint}`
      : "";
    elements.mobilePairNote.textContent = data.lan_access_enabled
      ? `Mantenha o computador e o celular conectados a mesma rede.${fingerprint}`
      : "Nao foi possivel abrir o acesso pela rede local.";
  } catch (error) {
    elements.mobilePairStatus.textContent = "Nao foi possivel preparar o pareamento";
    elements.mobilePairNote.textContent = error.message;
  }
}

async function copyMobilePairingLink() {
  const url = elements.mobilePairLink.href;
  if (!url || url.endsWith("#")) return;
  try {
    await navigator.clipboard.writeText(url);
    showToast("Link de pareamento copiado.");
  } catch (_error) {
    showToast("Nao foi possivel copiar o link automaticamente.", "error");
  }
}

function openSidebar() {
  elements.body.classList.add("sidebar-open");
  elements.backdrop.hidden = false;
}

function closeSidebar() {
  elements.body.classList.remove("sidebar-open");
  elements.backdrop.hidden = true;
}

function isDesktopViewport() {
  return window.matchMedia("(min-width: 821px)").matches;
}

function setSidebarCollapsed(collapsed) {
  state.sidebarCollapsed = collapsed;
  localStorage.setItem("celsius-sidebar-collapsed", collapsed ? "1" : "0");
  if (isDesktopViewport()) {
    elements.body.classList.toggle("sidebar-collapsed", collapsed);
    if (collapsed) {
      elements.body.classList.remove("sidebar-open");
      elements.backdrop.hidden = true;
    }
  }
}

function toggleSidebarCollapsed() {
  setSidebarCollapsed(!state.sidebarCollapsed);
}

function handleMenuButton() {
  if (isDesktopViewport()) {
    setSidebarCollapsed(false);
  } else {
    openSidebar();
  }
}

function showToast(message, type = "info") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  elements.toastRegion.append(toast);
  window.setTimeout(() => toast.remove(), 4200);
}

function setConnected(connected) {
  elements.localState.classList.toggle("offline", !connected);
  elements.localState.querySelector("span:last-child").textContent = connected
    ? "IA local ativa"
    : "Reconectando";
  const pill = document.querySelector(".privacy-state");
  if (pill) {
    pill.classList.toggle("offline", !connected);
    const label = pill.querySelector("span:not(.home-status-dot)");
    if (label) label.textContent = connected ? "IA local ativa" : "Reconectando";
  }
}

function renderMemories(items) {
  elements.memoryList.replaceChildren();
  elements.memoryCount.textContent = `${items.length} ${items.length === 1 ? "memoria" : "memorias"}`;
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "memory-empty";
    empty.textContent = "Nenhuma memoria cadastrada.";
    elements.memoryList.append(empty);
    return;
  }
  for (const memory of [...items].reverse()) {
    const row = document.createElement("div");
    row.className = "memory-item";
    const text = document.createElement("p");
    text.textContent = memory.text;
    const date = document.createElement("time");
    date.textContent = memory.date || "Local";
    row.append(text, date);
    if (memory.editable !== false && Number.isSafeInteger(memory.id) && memory.id > 0) {
      const actions = document.createElement("div");
      actions.className = "memory-actions";
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "memory-action";
      edit.textContent = "Editar";
      edit.setAttribute("aria-label", "Editar memoria");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "memory-action";
      remove.textContent = "Excluir";
      remove.setAttribute("aria-label", "Excluir memoria");
      edit.addEventListener("click", () => {
        const form = document.createElement("form");
        form.className = "memory-inline-editor";
        const editor = document.createElement("textarea");
        editor.value = memory.text;
        editor.maxLength = 2000;
        editor.setAttribute("aria-label", "Texto corrigido da memoria");
        const save = document.createElement("button");
        save.type = "submit";
        save.textContent = "Salvar correcao";
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.textContent = "Cancelar";
        cancel.addEventListener("click", () => actions.replaceChildren(edit, remove));
        form.append(editor, save, cancel);
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          const changed = editor.value.trim();
          if (!changed) {
            showToast("Informe a memoria corrigida.", "error");
            return;
          }
          save.disabled = true;
          try {
            await api(`/memories/${memory.id}`, {
              method: "PATCH", json: { expected_text: memory.text, text: changed }
            });
            await reloadMemories();
            showToast("Memoria corrigida neste computador.");
          } catch (error) {
            save.disabled = false;
            showToast(error.message, "error");
          }
        });
        actions.replaceChildren(form);
        editor.focus();
      });
      remove.addEventListener("click", async () => {
        if (!window.confirm("Excluir esta memoria? Esta acao nao pode ser desfeita.")) return;
        remove.disabled = true;
        try {
          await api(`/memories/${memory.id}`, {
            method: "DELETE", json: { expected_text: memory.text }
          });
          await reloadMemories();
          showToast("Memoria excluida neste computador.");
        } catch (error) {
          remove.disabled = false;
          showToast(error.message, "error");
        }
      });
      actions.append(edit, remove);
      row.append(actions);
    }
    elements.memoryList.append(row);
  }
}

async function reloadMemories() {
  const data = await api("/memories");
  renderMemories(data.items || []);
}

async function openMemories() {
  closeSidebar();
  try {
    const data = await api("/memories");
    renderMemories(data.items || []);
    elements.memoryDialog.showModal();
    elements.memoryInput.focus();
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function saveMemory(event) {
  event.preventDefault();
  const text = elements.memoryInput.value.trim();
  if (!text) return;
  try {
    await api("/memories", { method: "POST", json: { text } });
    elements.memoryInput.value = "";
    const data = await api("/memories");
    renderMemories(data.items || []);
    showToast("Memoria salva apenas neste computador.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function showView(view, educationKind = "") {
  const previousView = state.activeView;
  const educationActive = view === "education" && state.productMode === "education";
  const educationKinds = new Set(["students", "cases", "plans", "sessions", "attendance", "reports", "documents"]);
  if (educationActive && educationKinds.has(educationKind)) state.educationKind = educationKind;
  const agendaActive = view === "agenda" && state.agendaVisible;
  const documentsActive = view === "documents" && state.documentsVisible;
  const customersActive = view === "customers" && state.customersVisible;
  const suppliersActive = view === "suppliers" && state.suppliersVisible;
  const inventoryActive = view === "inventory" && state.inventoryVisible;
  const productsActive = view === "products_services" && state.productsVisible;
  const quotesActive = view === "quotes" && state.quotesVisible;
  const reportsActive = view === "reports" && state.reportsVisible;
  const casesActive = view === "cases_deadlines" && state.casesVisible;
  const adminActive = view === "admin" && state.adminVisible;
  const relationshipsActive = customersActive || suppliersActive;
  if (relationshipsActive) state.relationshipKind = customersActive ? "customers" : "suppliers";
  state.activeView = agendaActive
    ? "agenda"
    : documentsActive
      ? "documents"
      : relationshipsActive
        ? state.relationshipKind
        : inventoryActive
          ? "inventory"
          : productsActive
            ? "products_services"
            : quotesActive
              ? "quotes"
              : reportsActive
                ? "reports"
                : casesActive
                  ? "cases_deadlines"
                  : adminActive
                    ? "admin"
                    : educationActive
                      ? "education"
                      : "chat";
  if (state.activeView !== "chat" && state.jarvisEnabled) setJarvisEnabled(false);
  if (previousView !== state.activeView &&
      (relationshipsActive || ["customers", "suppliers"].includes(previousView))) {
    resetRelationshipView();
  }
  if (previousView === "agenda" && !agendaActive) resetAgendaView();
  if (previousView === "quotes" && !quotesActive) {
    closeRetentionPreview();
    resetQuoteEditor();
    state.quoteLoadSequence += 1;
    state.quoteItems = [];
  }
  const moduleActive = educationActive || agendaActive || documentsActive || relationshipsActive || inventoryActive || productsActive || quotesActive || reportsActive || casesActive;
  elements.chatStage.hidden = moduleActive || adminActive;
  elements.composerBand.hidden = moduleActive || adminActive;
  elements.educationView.hidden = !educationActive;
  elements.agendaView.hidden = !agendaActive;
  elements.documentsView.hidden = !documentsActive;
  elements.relationshipsView.hidden = !relationshipsActive;
  elements.inventoryView.hidden = !inventoryActive;
  elements.productsView.hidden = !productsActive;
  elements.quotesView.hidden = !quotesActive;
  elements.reportsView.hidden = !reportsActive;
  elements.casesView.hidden = !casesActive;
  elements.adminView.hidden = !adminActive;
  elements.chatButton.classList.toggle("active", !moduleActive && !adminActive);
  elements.educationNavItems.forEach((button) => {
    const active = educationActive && button.dataset.educationKind === state.educationKind;
    button.classList.toggle("active", active);
    button.toggleAttribute("aria-current", active);
  });
  elements.agendaButton.classList.toggle("active", agendaActive);
  elements.documentsButton.classList.toggle("active", documentsActive);
  elements.customersButton.classList.toggle("active", customersActive);
  elements.suppliersButton.classList.toggle("active", suppliersActive);
  elements.inventoryButton.classList.toggle("active", inventoryActive);
  elements.productsButton.classList.toggle("active", productsActive);
  elements.quotesButton.classList.toggle("active", quotesActive);
  elements.reportsButton.classList.toggle("active", reportsActive);
  elements.casesButton.classList.toggle("active", casesActive);
  elements.adminButton.classList.toggle("active", adminActive);
  elements.chatButton.toggleAttribute("aria-current", !moduleActive && !adminActive);
  elements.agendaButton.toggleAttribute("aria-current", agendaActive);
  elements.documentsButton.toggleAttribute("aria-current", documentsActive);
  elements.customersButton.toggleAttribute("aria-current", customersActive);
  elements.suppliersButton.toggleAttribute("aria-current", suppliersActive);
  elements.inventoryButton.toggleAttribute("aria-current", inventoryActive);
  elements.productsButton.toggleAttribute("aria-current", productsActive);
  elements.quotesButton.toggleAttribute("aria-current", quotesActive);
  elements.reportsButton.toggleAttribute("aria-current", reportsActive);
  elements.casesButton.toggleAttribute("aria-current", casesActive);
  elements.adminButton.toggleAttribute("aria-current", adminActive);
  elements.conversationTitle.textContent = educationActive
    ? "Celsius Educação"
    : agendaActive
    ? "Agenda"
    : documentsActive
      ? "Documentos"
      : customersActive
        ? "Clientes"
        : suppliersActive
          ? "Fornecedores"
          : inventoryActive
            ? "Estoque"
            : productsActive
              ? "Produtos e servicos"
              : quotesActive
                ? "Orcamentos"
                : reportsActive
                  ? "Relatorios"
                  : casesActive
                    ? "Processos e prazos"
                    : adminActive
                      ? "Painel Administrativo"
                      : state.chatTitle;
  closeSidebar();
  if (agendaActive) loadAgenda();
  if (documentsActive) loadDocuments();
  if (relationshipsActive) loadRelationships();
  if (inventoryActive) loadInventory();
  if (productsActive) loadProducts();
  if (quotesActive) loadQuotes();
  if (reportsActive) loadReports();
  if (casesActive) loadCases();
  if (adminActive) loadAdminDashboard();
  if (educationActive) window.CelsiusEducation?.activate(state.educationKind);
}

function productModeStorageKey() {
  return `celsius-product-mode:v2:${state.currentUser?.id || "local"}`;
}

function chatWorkspace() {
  return state.productMode === "education" ? "education" : "business";
}

function workApprovalStorageKey(workspace = chatWorkspace(), userId = state.currentUser?.id || "local") {
  return `celsius-work-approvals:${userId}:${workspace}`;
}

function workModulesStorageKey(workspace = chatWorkspace(), userId = state.currentUser?.id || "local") {
  return `celsius-work-modules:${userId}:${workspace}`;
}

function loadWorkspaceAutonomyPreferences() {
  const approval = sessionStorage.getItem(workApprovalStorageKey());
  state.workApprovalMode = ["ask", "approve_for_me", "full_access"].includes(approval) ? approval : "ask";
  state.workAccessModules = (sessionStorage.getItem(workModulesStorageKey()) || "").split(",").filter(Boolean);
  syncWorkAutonomy();
}

function clearWorkspaceAutonomyPreferences(userId) {
  for (const workspace of ["business", "education"]) {
    sessionStorage.removeItem(workApprovalStorageKey(workspace, userId));
    sessionStorage.removeItem(workModulesStorageKey(workspace, userId));
  }
  sessionStorage.removeItem("celsius-work-approvals");
  sessionStorage.removeItem("celsius-work-modules");
  state.workModuleRequestSequence += 1;
  state.workAvailableModules = [];
}

function agentModeStorageKey(workspace = chatWorkspace()) {
  return `celsius-agent-mode:${state.currentUser?.id || "local"}:${workspace}`;
}

function setProductMode(mode, persist = true) {
  const previousWorkspace = chatWorkspace();
  const previousProductMode = state.productMode;
  const nextProductMode = mode === "education" ? "education" : "business";
  if (previousProductMode !== nextProductMode && !parkActiveChat()) return false;
  if (nextProductMode === "education" && previousWorkspace === "business") {
    localStorage.setItem(agentModeStorageKey("business"), state.agentMode || "assistente");
  }
  state.productMode = nextProductMode;
  if (nextProductMode === "education") {
    state.agentMode = "escolar";
  } else if (previousProductMode === "education" && state.agentMode === "escolar") {
    const savedBusinessMode = localStorage.getItem(agentModeStorageKey("business"));
    const legacyMode = localStorage.getItem("celsius-agent-mode");
    state.agentMode = savedBusinessMode && savedBusinessMode !== "escolar"
      ? savedBusinessMode
      : legacyMode && legacyMode !== "escolar" ? legacyMode : "assistente";
  }
  if (previousWorkspace !== chatWorkspace()) state.workModuleRequestSequence += 1;
  loadWorkspaceAutonomyPreferences();
  elements.body.dataset.productMode = state.productMode;
  const education = state.productMode === "education";
  if (elements.modeSelect) elements.modeSelect.value = state.agentMode;
  localStorage.setItem("celsius-agent-mode", state.agentMode || "assistente");
  localStorage.setItem(agentModeStorageKey(), state.agentMode || "assistente");
  if (previousWorkspace !== chatWorkspace()) resetConversation();
  elements.educationNavGroup.hidden = !education;
  elements.sidebarModuleLabel.textContent = education ? "Ferramentas de Educação" : "Seu espaço";
  if (education) {
    elements.body.classList.add("celsius-modules-expanded");
    document.querySelector("#home-tools")?.setAttribute("aria-expanded", "true");
  }
  if (persist) localStorage.setItem(productModeStorageKey(), state.productMode);
  showView(education ? "education" : "chat");
  activateProductWorkspace();
  if (state.workMode) void loadWorkAutonomyModules();
  return true;
}

function activateProductWorkspace() {
  if (chatWorkspace() === "education") {
    state.reminderItems.clear();
    renderAgendaReminder();
    state.notificationItems = [];
    state.notificationCount = 0;
    elements.notificationBadge.hidden = true;
    elements.notificationsPanel.hidden = true;
    loadConversations();
    return;
  }
  void Promise.all([
    loadNavigation(),
    loadConversations(),
    loadAgenda(),
    loadDueReminders(),
    loadDocuments(),
    loadInventory(),
    loadProducts(),
    loadNotifications(),
  ]);
}

async function loadNavigation() {
  if (chatWorkspace() !== "business") return;
  try {
    const [data, catalog] = await Promise.all([api("/navigation"), api("/modules")]);
    state.sidebarPreferences = data.preferences || {};
    elements.memoryButton.hidden = state.sidebarPreferences.show_memories === false;
    document.querySelector(".conversation-section").hidden = state.sidebarPreferences.show_conversations === false;
    const available = (catalog.items || []).filter(item => item.enabled && item.status === "ready");
    const visible = new Set((data.items || []).map(item => item.id));
    state.agendaVisible = available.some((item) => item.id === "agenda");
    state.documentsVisible = available.some((item) => item.id === "knowledge");
    state.customersVisible = available.some((item) => item.id === "customers");
    state.suppliersVisible = available.some((item) => item.id === "suppliers");
    state.inventoryVisible = available.some((item) => item.id === "inventory");
    state.productsVisible = available.some((item) => item.id === "products_services");
    state.quotesVisible = available.some((item) => item.id === "quotes");
    state.reportsVisible = available.some((item) => item.id === "reports");
    state.casesVisible = available.some((item) => item.id === "cases_deadlines");
    elements.agendaButton.hidden = !visible.has("agenda");
    elements.documentsButton.hidden = !visible.has("knowledge");
    elements.customersButton.hidden = !visible.has("customers");
    elements.suppliersButton.hidden = !visible.has("suppliers");
    elements.inventoryButton.hidden = !visible.has("inventory");
    elements.productsButton.hidden = !visible.has("products_services");
    elements.quotesButton.hidden = !visible.has("quotes");
    elements.reportsButton.hidden = !visible.has("reports");
    elements.casesButton.hidden = !visible.has("cases_deadlines");
    if (!state.agendaVisible && state.activeView === "agenda") showView("chat");
    if (!state.documentsVisible && state.activeView === "documents") showView("chat");
    if (!state.customersVisible && state.activeView === "customers") showView("chat");
    if (!state.suppliersVisible && state.activeView === "suppliers") showView("chat");
    if (!state.inventoryVisible && state.activeView === "inventory") showView("chat");
    if (!state.productsVisible && state.activeView === "products_services") showView("chat");
    if (!state.quotesVisible && state.activeView === "quotes") showView("chat");
    if (!state.reportsVisible && state.activeView === "reports") showView("chat");
    if (!state.casesVisible && state.activeView === "cases_deadlines") showView("chat");
  } catch (error) {
    showToast(`Modulos: ${error.message}`, "error");
  }
}

const sidebarModuleIds = ["knowledge", "agenda", "reports", "customers", "suppliers", "inventory", "products_services", "quotes", "cases_deadlines"];
const sidebarModuleDescriptions = {
  knowledge: "Arquivos, materiais de aula e documentos",
  agenda: "Compromissos, aulas e lembretes",
  reports: "Relatórios e resumos",
  customers: "Cadastros de clientes e contatos",
  suppliers: "Cadastros de fornecedores",
  inventory: "Itens, entradas e saídas de estoque",
  products_services: "Catálogo de produtos e serviços",
  quotes: "Orçamentos e propostas",
  cases_deadlines: "Processos e acompanhamento de prazos",
};
const sidebarModuleNames = { products_services: "Produtos e serviços", quotes: "Orçamentos", reports: "Relatórios" };

async function openSidebarPreferences() {
  const dialog = document.querySelector("#sidebar-preferences-dialog");
  const list = document.querySelector("#sidebar-module-list");
  const status = document.querySelector("#sidebar-preferences-status");
  list.replaceChildren();
  status.textContent = "Carregando seu menu…";
  document.querySelector("#sidebar-preferences-save").disabled = true;
  dialog.showModal();
  try {
    const [catalog, navigation] = await Promise.all([api("/modules"), api("/navigation")]);
    if (!dialog.open) return;
    state.sidebarModuleDraft = (catalog.items || []).map(item => ({ ...item }));
    const preferences = navigation.preferences || {};
    document.querySelector("#sidebar-show-memories").checked = preferences.show_memories !== false;
    document.querySelector("#sidebar-show-conversations").checked = preferences.show_conversations !== false;
    renderSidebarModuleChoices();
    document.querySelector("#sidebar-preferences-save").disabled = false;
  } catch (error) {
    status.textContent = `Não foi possível carregar: ${error.message}`;
  }
}

function renderSidebarModuleChoices() {
  const list = document.querySelector("#sidebar-module-list");
  const focusedKey = list.contains(document.activeElement) ? document.activeElement.dataset.choiceKey : null;
  list.replaceChildren();
  for (const id of sidebarModuleIds) {
    const module = state.sidebarModuleDraft.find(item => item.id === id);
    if (!module) continue;
    const row = document.createElement("div");
    row.className = "sidebar-module-row";
    row.classList.toggle("module-disabled", !module.enabled);
    const description = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = sidebarModuleNames[id] || module.name;
    const detail = document.createElement("small");
    detail.textContent = sidebarModuleDescriptions[id];
    description.append(title, detail);
    row.append(description);
    for (const field of ["enabled", "sidebar_visible"]) {
      const label = document.createElement("label");
      label.className = "sidebar-module-toggle";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.dataset.choiceKey = `${id}-${field}`;
      input.checked = field === "enabled" ? module.enabled : module.enabled && module.sidebar_visible !== false;
      input.disabled = module.status !== "ready" || (field === "sidebar_visible" && !module.enabled);
      input.setAttribute("aria-label", `${field === "enabled" ? "Ativar" : "Mostrar no menu"} ${title.textContent}`);
      input.addEventListener("change", () => {
        module[field] = input.checked;
        if (field === "enabled" && input.checked) module.sidebar_visible = true;
        renderSidebarModuleChoices();
      });
      label.append(input);
      row.append(label);
    }
    list.append(row);
  }
  const selected = state.sidebarModuleDraft.filter(item => sidebarModuleIds.includes(item.id) && item.enabled);
  const visible = selected.filter(item => item.sidebar_visible !== false);
  document.querySelectorAll("[data-sidebar-preset]").forEach(button => {
    const ids = button.dataset.sidebarPreset === "education" ? ["knowledge", "agenda", "reports"]
      : button.dataset.sidebarPreset === "business" ? sidebarModuleIds : [];
    button.setAttribute("aria-pressed", String(selected.length === ids.length && selected.every(item => ids.includes(item.id))));
  });
  document.querySelector("#sidebar-preferences-status").textContent = `${selected.length} módulos ativos · ${visible.length} atalhos visíveis`;
  if (focusedKey) list.querySelector(`[data-choice-key="${focusedKey}"]`)?.focus({ preventScroll: true });
}

function applySidebarPreset(preset) {
  const selected = preset === "education" ? ["knowledge", "agenda", "reports"]
    : preset === "business" ? sidebarModuleIds : [];
  for (const module of state.sidebarModuleDraft) {
    if (!sidebarModuleIds.includes(module.id)) continue;
    module.enabled = selected.includes(module.id) && module.status === "ready";
    module.sidebar_visible = module.enabled;
  }
  renderSidebarModuleChoices();
}

async function saveSidebarPreferences(event) {
  event.preventDefault();
  const save = document.querySelector("#sidebar-preferences-save");
  save.disabled = true;
  if (chatWorkspace() !== "business") {
    save.disabled = false;
    return;
  }
  const json = {
    enabled: state.sidebarModuleDraft.filter(item => item.enabled || item.mandatory).map(item => item.id),
    sidebar_visible: Object.fromEntries(state.sidebarModuleDraft.map(item => [item.id, item.sidebar_visible !== false])),
    show_memories: document.querySelector("#sidebar-show-memories").checked,
    show_conversations: document.querySelector("#sidebar-show-conversations").checked,
  };
  try {
    await api("/settings/sidebar", { method: "PATCH", json });
    await loadNavigation();
    document.querySelector("#sidebar-preferences-dialog").close();
    showToast("Seu menu foi salvo. Você pode ajustá-lo quando quiser.", "success");
  } catch (error) {
    document.querySelector("#sidebar-preferences-status").textContent = `Não foi possível salvar: ${error.message}`;
  } finally {
    save.disabled = false;
  }
}

async function openWhatsAppDialog() {
  document.querySelector("#whatsapp-dialog").showModal();
  await refreshWhatsAppConnection();
  if (state.whatsappPollTimer) window.clearInterval(state.whatsappPollTimer);
  state.whatsappPollTimer = window.setInterval(refreshWhatsAppConnection, 4000);
}

async function refreshWhatsAppConnection() {
  const status = document.querySelector("#whatsapp-status");
  const qr = document.querySelector("#whatsapp-qr");
  const frame = document.querySelector("#whatsapp-qr-frame");
  try {
    const data = await api("/whatsapp/status");
    if (!document.querySelector("#whatsapp-dialog").open) return;
    const examples = data.explicit_module_access === true ? [
      "“acesse ESTOQUE e gere um relatório do estoque”",
      "“acesse ESTOQUE e dê entrada de 10 peças do item X”",
      "“acesse CANAIS E NOTIFICAÇÕES e mande mensagem para João: o relatório está pronto”",
    ] : [
      "“Celsius, gere um relatório do estoque”",
      "“Celsius, dê entrada de 10 peças do item X”",
      "“Mande mensagem para João: o relatório está pronto”",
    ];
    document.querySelectorAll(".whatsapp-examples p").forEach((item, index) => {
      item.textContent = examples[index] || "";
    });
    document.querySelector(".whatsapp-examples small").textContent = data.explicit_module_access === true
      ? "Libere os dados na mesma mensagem do pedido. A liberação vale só para aquele pedido e exige o módulo habilitado. AJUDA mostra as fontes disponíveis. Use STATUS, CANCELAR ou NOVA CONVERSA. Envios a contatos exigem uma confirmação separada."
      : "Também pode usar AJUDA, STATUS, CANCELAR e NOVA CONVERSA. Antes de enviar a um contato, você verá o texto e confirmará no próprio WhatsApp.";
    const labels = {disconnected:"Conexão pausada. Clique em Conectar para começar.",
      connecting:"Preparando a conexão…", pairing:"Escaneie o QR Code com seu WhatsApp.",
      connected:data.welcome_sent ? "Conectado. A mensagem inicial foi enviada à conversa com seu próprio número (Você)." : "Conectado. Preparando sua conversa com o Celsius…",
      reconnecting:"Reconectando ao WhatsApp…", error:"Não foi possível conectar. Tente novamente."};
    status.textContent = data.error || data.welcome_error || labels[data.state] || "Verificando conexão…";
    const educationContacts = document.querySelector("#whatsapp-education-contacts");
    const phones = Array.isArray(data.education_contacts) ? data.education_contacts : [];
    educationContacts.textContent = phones.length
      ? `Telefones escolares autorizados: ${phones.map(phone => `+${phone}`).join(", ")}`
      : "Nenhum telefone escolar autorizado.";
    if (data.delivery?.uncertain) {
      status.textContent += " Há resultados sem confirmação de entrega. Confira sua conversa e envie REENVIAR RESULTADO se necessário.";
    } else if (data.delivery?.queued) {
      status.textContent += ` ${data.delivery.queued} entrega(s) aguardando envio.`;
    }
    const selfChat = document.querySelector("#whatsapp-self-chat");
    const openChat = document.querySelector("#whatsapp-open-chat");
    // Only accept the canonical link built from this account's connected identity.
    const chatUrl = /^https:\/\/wa\.me\/\d{10,15}$/.test(data.self_chat_url || "") ? data.self_chat_url : "";
    selfChat.hidden = !data.connected || !chatUrl;
    if (chatUrl && data.connected) openChat.href = chatUrl;
    else openChat.removeAttribute("href");
    frame.hidden = !data.qr_image;
    if (data.qr_image && qr.getAttribute("src") !== data.qr_image) qr.src = data.qr_image;
    if (!data.qr_image) qr.removeAttribute("src");
    document.querySelector("#whatsapp-connect").disabled = ["connecting", "pairing", "connected", "reconnecting"].includes(data.state);
    document.querySelector("#whatsapp-pause").disabled = data.state === "disconnected";
    document.querySelector("#whatsapp-button span").textContent = data.connected ? "WhatsApp conectado" : "Conectar WhatsApp";
  } catch (error) {
    frame.hidden = true;
    qr.removeAttribute("src");
    document.querySelector("#whatsapp-self-chat").hidden = true;
    document.querySelector("#whatsapp-open-chat").removeAttribute("href");
    status.textContent = error.message;
  }
}

async function updateWhatsAppConnection(action) {
  const button = document.querySelector(`#whatsapp-${action}`);
  button.disabled = true;
  document.querySelector("#whatsapp-status").textContent = action === "connect" ? "Preparando a conexão…" : "Pausando conexão…";
  try {
    await api(`/whatsapp/${action}`, {method:"POST"});
    await refreshWhatsAppConnection();
  } catch (error) {
    document.querySelector("#whatsapp-status").textContent = error.message;
    button.disabled = false;
  }
}

function agendaDateParts(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return { date: "Data invalida", time: "" };
  return {
    date: new Intl.DateTimeFormat("pt-BR", {
      weekday: "short",
      day: "2-digit",
      month: "short",
    }).format(date),
    time: new Intl.DateTimeFormat("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date),
  };
}

function matchesAgendaFilters(item) {
  const query = elements.agendaSearch.value.trim().toLocaleLowerCase("pt-BR");
  const status = elements.agendaStatusFilter.value;
  const haystack = [item.title, item.customer, item.responsible, item.location, item.notes]
    .join(" ")
    .toLocaleLowerCase("pt-BR");
  return (!query || haystack.includes(query)) && (!status || item.status === status);
}

function agendaStatusSelect(item) {
  const select = document.createElement("select");
  select.className = "agenda-status-select";
  select.disabled = state.currentUser?.role === "viewer";
  select.setAttribute("aria-label", `Status de ${item.title}`);
  for (const status of ["Agendado", "Confirmado", "Concluido", "Remarcar", "Cancelado"]) {
    const option = document.createElement("option");
    option.value = status;
    option.textContent = status;
    option.selected = status === item.status;
    select.append(option);
  }
  select.addEventListener("change", async () => {
    if (state.currentUser?.role === "viewer" || state.activeView !== "agenda") return;
    const user = state.currentUser;
    const previous = item.status;
    const current = () => user === state.currentUser && state.activeView === "agenda" &&
      state.agendaVisible;
    try {
      await api(`/agenda/${encodeURIComponent(item.id)}`, {
        method: "PATCH",
        json: { status: select.value },
      });
      if (!current()) return;
      showToast("Status atualizado.");
      await loadAgenda();
    } catch (error) {
      if (!current()) return;
      select.value = previous;
      showToast(error.message, "error");
    }
  });
  return select;
}

function renderAgenda() {
  const page = state.agendaPage;
  const items = state.agendaItems;
  elements.agendaList.replaceChildren();
  elements.agendaEmpty.hidden = items.length > 0 || page.loading || !page.loaded;
  const totals = page.metrics;
  if (totals) {
    const activeCount = totals.active;
    elements.agendaSummary.textContent = `${activeCount} ${activeCount === 1 ? "compromisso ativo" : "compromissos ativos"} · ${totals.total} no total`;
  } else {
    elements.agendaSummary.textContent = page.error || (page.loading ? "Consultando agenda..." : "Agenda local");
  }
  const first = items.length ? page.offset + 1 : 0;
  const last = page.offset + items.length;
  const extent = page.filteredCount != null ? ` de ${page.filteredCount}` : (page.hasMore ? " (há mais)" : "");
  elements.agendaPageLabel.textContent = page.error || (page.loading ? "Buscando..." : page.loaded ? `Mostrando ${first}–${last}${extent}` : "");
  elements.agendaPrevious.disabled = page.loading || !page.loaded || page.offset === 0;
  elements.agendaNext.disabled = page.loading || !page.loaded || !page.hasMore;
  elements.agendaCancelRead.hidden = !page.loading;

  for (const item of items) {
    const row = document.createElement("tr");
    const parts = agendaDateParts(item.starts_at);

    const dateCell = document.createElement("td");
    dateCell.className = "agenda-date";
    const dateStrong = document.createElement("strong");
    dateStrong.textContent = parts.date;
    const time = document.createElement("span");
    time.textContent = parts.time;
    dateCell.append(dateStrong, time);

    const titleCell = document.createElement("td");
    titleCell.className = "agenda-title";
    const title = document.createElement("strong");
    title.textContent = item.title;
    const responsible = document.createElement("span");
    responsible.textContent = item.responsible ? `Responsavel: ${item.responsible}` : "Sem responsavel definido";
    titleCell.append(title, responsible);

    const contactCell = document.createElement("td");
    contactCell.className = "agenda-contact";
    const customer = document.createElement("span");
    customer.textContent = item.customer || "Sem cliente vinculado";
    const location = document.createElement("span");
    location.textContent = item.location || "Local nao informado";
    contactCell.append(customer, location);

    const statusCell = document.createElement("td");
    statusCell.append(agendaStatusSelect(item));

    const actionsCell = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "agenda-row-actions";
    const edit = document.createElement("button");
    edit.className = "icon-button";
    edit.type = "button";
    edit.title = "Editar compromisso";
    edit.setAttribute("aria-label", `Editar ${item.title}`);
    edit.innerHTML = svg.edit;
    edit.addEventListener("click", () => openAgendaDialog(item));
    const remove = document.createElement("button");
    remove.className = "icon-button delete-action";
    remove.type = "button";
    remove.title = "Excluir compromisso";
    remove.setAttribute("aria-label", `Excluir ${item.title}`);
    remove.innerHTML = svg.trash;
    remove.addEventListener("click", () => deleteAgendaItem(item));
    actions.append(edit, remove);
    actionsCell.append(actions);
    row.append(dateCell, titleCell, contactCell, statusCell, actionsCell);
    elements.agendaList.append(row);
  }
}

function invalidateAgendaRead() {
  const page = state.agendaPage;
  clearTimeout(page.timer);
  page.timer = null;
  page.sequence += 1;
  page.controller?.abort();
  page.controller = null;
  page.loading = false;
}

function resetAgendaView({ clearReminders = false } = {}) {
  invalidateAgendaRead();
  state.agendaDialogSequence += 1;
  Object.assign(state.agendaPage, {
    offset: 0, hasMore: false, filteredCount: null, metrics: null,
    loading: false, loaded: false, error: "", legacy: false,
  });
  state.agendaItems = [];
  elements.agendaSearch.value = "";
  elements.agendaStatusFilter.value = "";
  if (elements.agendaDialog.open) elements.agendaDialog.close();
  elements.agendaSave.disabled = false;
  if (clearReminders) {
    state.reminderItems.clear();
    renderAgendaReminder();
  }
  renderAgenda();
}

function cancelAgendaRead() {
  invalidateAgendaRead();
  state.agendaItems = [];
  Object.assign(state.agendaPage, {
    hasMore: false, filteredCount: null, metrics: null,
    loaded: false, error: "Consulta cancelada.",
  });
  renderAgenda();
}

function scheduleAgendaSearch() {
  invalidateAgendaRead();
  Object.assign(state.agendaPage, {
    offset: 0, loading: true, loaded: false, hasMore: false,
    filteredCount: null, metrics: null, error: "",
  });
  state.agendaItems = [];
  renderAgenda();
  state.agendaPage.timer = setTimeout(() => loadAgenda({ offset: 0 }), 200);
}

function legacyAgendaPage(data, offset, limit) {
  const all = data.items || [];
  const filtered = all.filter(matchesAgendaFilters);
  return {
    items: filtered.slice(offset, offset + limit),
    has_more: offset + limit < filtered.length,
    filtered_count: filtered.length,
    metrics: {
      total: all.length,
      active: all.filter((item) => !["Concluido", "Cancelado"].includes(item.status)).length,
    },
  };
}

async function loadAgenda({ offset = state.agendaPage.offset } = {}) {
  if (!state.agendaVisible || state.activeView !== "agenda") return;
  invalidateAgendaRead();
  const page = state.agendaPage;
  const sequence = page.sequence;
  const user = state.currentUser;
  const controller = new AbortController();
  Object.assign(page, {
    offset, controller, loading: true, loaded: false, error: "",
    hasMore: false, filteredCount: null, metrics: null,
  });
  state.agendaItems = [];
  renderAgenda();
  const current = () => page.sequence === sequence && state.currentUser === user &&
    state.agendaVisible && state.activeView === "agenda" && !controller.signal.aborted;
  const params = new URLSearchParams({
    search: elements.agendaSearch.value.trim(),
    status: elements.agendaStatusFilter.value,
    limit: String(page.limit), offset: String(offset),
    count_matches: String(Boolean(elements.agendaSearch.value.trim() || elements.agendaStatusFilter.value)),
  });
  const deadline = setTimeout(() => {
    if (!current()) return;
    cancelAgendaRead();
    page.error = "A consulta excedeu o prazo. Atualize para tentar novamente.";
    renderAgenda();
  }, 31000);
  try {
    let data;
    if (!page.legacy) {
      try {
        data = await api(`/agenda/view?${params}`, { signal: controller.signal });
      } catch (error) {
        if (!current()) return;
        if (![404, 405].includes(error.status)) throw error;
        // Frontend novo pode chegar antes de um servidor legado ser reiniciado.
        page.legacy = true;
      }
    }
    if (!current()) return;
    if (page.legacy) {
      const full = await api("/agenda", { signal: controller.signal });
      if (!current()) return;
      data = legacyAgendaPage(full, offset, page.limit);
    }
    if (!current()) return;
    state.agendaItems = data.items || [];
    Object.assign(page, {
      hasMore: Boolean(data.has_more), filteredCount: data.filtered_count ?? null,
      metrics: data.metrics, loading: false, loaded: true, error: "",
    });
    renderAgenda();
  } catch (error) {
    if (!current()) return;
    state.agendaItems = [];
    Object.assign(page, {
      loading: false, loaded: false, metrics: null,
      hasMore: false, filteredCount: null, error: error.message,
    });
    if (error.status === 403 && elements.agendaDialog.open) elements.agendaDialog.close();
    renderAgenda();
  } finally {
    clearTimeout(deadline);
    if (page.sequence === sequence) {
      if (!current()) resetAgendaView();
      else page.controller = null;
    }
  }
}

function refreshAgendaIfIdle() {
  if (!state.agendaPage.loading) loadAgenda();
}

function defaultAgendaDate() {
  const date = new Date(Date.now() + 60 * 60 * 1000);
  date.setMinutes(Math.ceil(date.getMinutes() / 15) * 15, 0, 0);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function openAgendaDialog(item = null) {
  if (state.currentUser?.role === "viewer" || state.activeView !== "agenda") return;
  state.agendaDialogSequence += 1;
  elements.agendaForm.reset();
  elements.agendaId.value = item?.id || "";
  elements.agendaDialogTitle.textContent = item ? "Editar compromisso" : "Novo compromisso";
  elements.agendaTitle.value = item?.title || "";
  elements.agendaType.value = item?.event_type || "Reuniao";
  elements.agendaStartsAt.value = item?.starts_at || defaultAgendaDate();
  elements.agendaCustomer.value = item?.customer || "";
  elements.agendaResponsible.value = item?.responsible || "";
  elements.agendaLocation.value = item?.location || "";
  elements.agendaReminder.value = String(item?.reminder_minutes ?? 15);
  elements.agendaStatus.value = item?.status || "Agendado";
  elements.agendaNotes.value = item?.notes || "";
  elements.agendaDialog.showModal();
  elements.agendaTitle.focus();
}

async function saveAgendaItem(event) {
  event.preventDefault();
  if (state.currentUser?.role === "viewer" || state.activeView !== "agenda") return;
  const user = state.currentUser;
  const dialogSequence = state.agendaDialogSequence;
  const current = () => user === state.currentUser && state.activeView === "agenda" &&
    state.agendaVisible && elements.agendaDialog.open &&
    dialogSequence === state.agendaDialogSequence;
  const eventId = elements.agendaId.value;
  const payload = {
    title: elements.agendaTitle.value.trim(),
    event_type: elements.agendaType.value,
    starts_at: elements.agendaStartsAt.value,
    customer: elements.agendaCustomer.value.trim(),
    responsible: elements.agendaResponsible.value.trim(),
    location: elements.agendaLocation.value.trim(),
    reminder_minutes: Number(elements.agendaReminder.value),
    status: elements.agendaStatus.value,
    notes: elements.agendaNotes.value.trim(),
  };
  elements.agendaSave.disabled = true;
  try {
    await api(eventId ? `/agenda/${encodeURIComponent(eventId)}` : "/agenda", {
      method: eventId ? "PATCH" : "POST",
      json: payload,
    });
    if (!current()) return;
    elements.agendaDialog.close();
    await loadAgenda();
    if (user !== state.currentUser || state.activeView !== "agenda") return;
    await loadDueReminders();
    if (user === state.currentUser) showToast(eventId ? "Compromisso atualizado." : "Compromisso criado.");
  } catch (error) {
    if (current()) showToast(error.message, "error");
  } finally {
    if (dialogSequence === state.agendaDialogSequence && user === state.currentUser) {
      elements.agendaSave.disabled = false;
    }
  }
}

async function deleteAgendaItem(item) {
  if (state.currentUser?.role === "viewer" || state.activeView !== "agenda") return;
  if (!window.confirm(`Excluir o compromisso "${item.title}"?`)) return;
  const user = state.currentUser;
  const current = () => user === state.currentUser && state.activeView === "agenda" &&
    state.agendaVisible;
  try {
    await api(`/agenda/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    if (!current()) return;
    state.reminderItems.delete(item.id);
    renderAgendaReminder();
    await loadAgenda();
    if (current()) showToast("Compromisso excluido.");
  } catch (error) {
    if (current()) showToast(error.message, "error");
  }
}

function playReminderBeep() {
  try {
    const AudioEngine = window.AudioContext || window.webkitAudioContext;
    if (!AudioEngine) return;
    state.audioContext ||= new AudioEngine();
    const context = state.audioContext;
    const start = context.currentTime;
    for (const [offset, frequency] of [[0, 740], [0.18, 940]]) {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.frequency.value = frequency;
      gain.gain.setValueAtTime(0.0001, start + offset);
      gain.gain.exponentialRampToValueAtTime(0.12, start + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + offset + 0.14);
      oscillator.connect(gain).connect(context.destination);
      oscillator.start(start + offset);
      oscillator.stop(start + offset + 0.16);
    }
  } catch (_error) {
    // The visual alert remains active when the browser blocks automatic audio.
  }
}

function renderAgendaReminder() {
  const reminders = [...state.reminderItems.values()];
  elements.agendaAlert.hidden = reminders.length === 0;
  elements.agendaAlertList.replaceChildren();
  if (!reminders.length) {
    window.clearInterval(state.reminderBeepTimer);
    state.reminderBeepTimer = null;
    return;
  }
  for (const reminder of reminders) {
    const line = document.createElement("div");
    const parts = agendaDateParts(reminder.starts_at);
    line.textContent = `${reminder.title} · ${parts.date}, ${parts.time}${reminder.location ? ` · ${reminder.location}` : ""}`;
    elements.agendaAlertList.append(line);
  }
  playReminderBeep();
  if (!state.reminderBeepTimer) {
    state.reminderBeepTimer = window.setInterval(playReminderBeep, 8_000);
  }
}

function showAgendaReminders(items) {
  for (const item of items) state.reminderItems.set(item.id, item);
  renderAgendaReminder();
}

async function loadDueReminders() {
  if (chatWorkspace() !== "business" || !state.agendaVisible) return;
  try {
    const data = await api("/agenda/reminders/due");
    showAgendaReminders(data.items || []);
  } catch (_error) {
    // The next refresh or WebSocket event retries the local reminder check.
  }
}

async function acknowledgeAgendaReminders() {
  const ids = [...state.reminderItems.keys()];
  if (!ids.length) return;
  elements.agendaAlertDismiss.disabled = true;
  try {
    await Promise.all(
      ids.map((eventId) => api(`/agenda/${encodeURIComponent(eventId)}/acknowledge`, { method: "POST" })),
    );
    state.reminderItems.clear();
    renderAgendaReminder();
    await loadAgenda();
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.agendaAlertDismiss.disabled = false;
  }
}

function formatFileSize(bytes) {
  const size = Number(bytes) || 0;
  if (size < 1024) return size ? `${size} B` : "Arquivo legado";
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function documentStatusClass(status) {
  const normalized = (status || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  if (normalized === "indexado") return "indexed";
  if (normalized === "processando") return "processing";
  if (normalized === "revisar") return "review";
  if (normalized === "interrompido") return "review";
  return "";
}

function documentSourceAvailable(item) {
  // Fail closed: unknown and missing sources are not active documents.
  // The authenticated API reports file_available for every catalog entry.
  return item.file_available === true;
}

function matchesDocumentFilters(item) {
  if (!documentSourceAvailable(item) && !elements.documentsShowUnavailable?.checked) return false;
  const query = elements.documentsFilter.value.trim().toLocaleLowerCase("pt-BR");
  const status = elements.documentsStatusFilter.value;
  const haystack = [item.title, item.filename, item.category, item.origin, item.responsible]
    .join(" ")
    .toLocaleLowerCase("pt-BR");
  return (!query || haystack.includes(query)) && (!status || item.status === status);
}

function renderDocumentMetrics() {
  const available = state.documentItems.filter(documentSourceAvailable);
  const missing = state.documentItems.length - available.length;
  const indexed = available.filter((item) => item.status === "Indexado").length;
  const processing = available.filter((item) => item.status === "Processando").length;
  const chunks = available.reduce((total, item) => total + (Number(item.chunk_count) || 0), 0);
  const bytes = available.reduce((total, item) => total + (Number(item.size) || 0), 0);
  if (elements.documentsUnavailableNote) elements.documentsUnavailableNote.hidden = missing === 0;
  if (elements.documentsUnavailableCount) {
    elements.documentsUnavailableCount.textContent = missing === 1
      ? "1 registro sem arquivo original — não disponível para consulta."
      : `${missing} registros sem arquivo original — não disponíveis para consulta.`;
  }
  elements.documentsTotal.textContent = String(available.length);
  elements.documentsIndexed.textContent = String(indexed);
  elements.documentsProcessing.textContent = String(processing);
  elements.documentsChunks.textContent = String(chunks);
  elements.documentsSummary.textContent = `${indexed} indexados · ${formatFileSize(bytes)} armazenados localmente`;
}

function documentActionButton({ icon, label, className = "", handler, disabled = false }) {
  const button = document.createElement("button");
  button.className = `icon-button ${className}`.trim();
  button.type = "button";
  button.title = label;
  button.setAttribute("aria-label", label);
  button.innerHTML = icon;
  button.disabled = disabled;
  button.addEventListener("click", handler);
  return button;
}

function canWithdrawDocument(item) {
  const permissions = state.currentUser?.module_permissions?.knowledge;
  return Boolean(item.processing?.can_cancel) && state.currentUser?.role !== "viewer"
    && state.currentUser?.module_permissions_version === 1
    && Array.isArray(permissions) && permissions.includes("write");
}

function canRecoverDocument(item) {
  const user = state.currentUser;
  const permissions = user?.module_permissions?.knowledge;
  return Boolean(state.documentRecoveryEnabled && user?.id && item.managed && item.file_available
    && item.status === "Processando" && item.processing_unconfirmed && !item.processing)
    && user.role !== "viewer" && user.module_permissions_version === 1
    && Array.isArray(permissions) && permissions.includes("write");
}

function canReconcileDocument(item) {
  const user = state.currentUser;
  const permissions = user?.module_permissions?.knowledge;
  return Boolean(state.documentCompletionEnabled && user?.id && item.managed && item.file_available
    && item.status === "Indexado" && !item.processing)
    && user.role !== "viewer" && user.module_permissions_version === 1
    && Array.isArray(permissions) && permissions.includes("write");
}

function canInterruptDocument(item) {
  const permissions = state.currentUser?.module_permissions?.knowledge;
  return Boolean(item.processing?.can_interrupt) && state.currentUser?.role !== "viewer"
    && state.currentUser?.module_permissions_version === 1
    && Array.isArray(permissions) && permissions.includes("write");
}

function documentProcessingText(item) {
  const job = item.processing;
  if (item.status === "Processando" && item.processing_unconfirmed && !job) {
    return "Execução não confirmada nesta instância · verifique o servidor";
  }
  if (item.status !== "Processando" || !job || !["queued", "processing", "cancelling"].includes(job.status)) return "";
  const labels = {
    queued: "Na fila",
    extracting: "Extraindo texto",
    indexing: "Criando índice de pesquisa",
    persisting: "Salvando resultado",
    cancelling: "Interrompendo processamento",
  };
  const label = labels[job.phase];
  if (!label) return "";
  if (job.status === "cancelling") return `${label} · aguardando a etapa atual`;
  const milliseconds = Number(job.timings?.[job.status === "queued" ? "queue_ms" : "processing_ms"]);
  if (!Number.isFinite(milliseconds) || milliseconds < 0) return label;
  const seconds = Math.floor(milliseconds / 1000).toLocaleString("pt-BR");
  return `${label} · ${seconds} s ${job.status === "queued" ? "de espera" : "de processamento"}`;
}

function newestDocumentJob(current, incoming) {
  if (!current || !incoming) return incoming;
  if (current.id === incoming.id) {
    if (Number(current.revision || 0) > Number(incoming.revision || 0)) return current;
    if (Number(current.revision || 0) === Number(incoming.revision || 0)
      && Number(current.timings?.total_ms || 0) > Number(incoming.timings?.total_ms || 0)) return current;
  } else if (Date.parse(current.created_at) > Date.parse(incoming.created_at)) {
    return current;
  }
  return incoming;
}

function documentPageItems(items) {
  const pageSize = 50;
  const lastPage = Math.max(0, Math.ceil(items.length / pageSize) - 1);
  state.documentPage = Math.min(lastPage, Math.max(0, Number(state.documentPage) || 0));
  const offset = state.documentPage * pageSize;
  elements.documentsPagination.hidden = items.length <= pageSize;
  elements.documentsPageLabel.textContent = items.length
    ? `${(offset + 1).toLocaleString("pt-BR")}–${Math.min(offset + pageSize, items.length).toLocaleString("pt-BR")} de ${items.length.toLocaleString("pt-BR")} documentos`
    : "Nenhum documento";
  elements.documentsPrevious.disabled = state.documentPage === 0;
  elements.documentsNext.disabled = state.documentPage >= lastPage;
  return items.slice(offset, offset + pageSize);
}

function moveDocumentsPage(direction) {
  state.documentPage = (Number(state.documentPage) || 0) + direction;
  renderDocuments();
}

function filterDocuments() {
  state.documentPage = 0;
  renderDocuments();
}

function renderDocuments() {
  renderDocumentMetrics();
  const items = state.documentItems.filter(matchesDocumentFilters);
  elements.documentsList.replaceChildren();
  elements.documentsEmpty.hidden = items.length > 0;

  for (const item of documentPageItems(items)) {
    const row = document.createElement("tr");
    const titleCell = document.createElement("td");
    titleCell.className = "document-title";
    const title = document.createElement("strong");
    title.textContent = item.title;
    title.title = item.title;
    const file = document.createElement("span");
    file.textContent = `${item.document_type || "Outro"} · ${formatFileSize(item.size)}`;
    titleCell.append(title, file);

    const metadataCell = document.createElement("td");
    metadataCell.className = "document-metadata";
    const category = document.createElement("strong");
    category.textContent = item.category || "Sem categoria";
    const origin = document.createElement("span");
    origin.textContent = item.origin || item.responsible || "Origem nao informada";
    metadataCell.append(category, origin);

    const statusCell = document.createElement("td");
    const status = document.createElement("span");
    const sourceMissing = !documentSourceAvailable(item);
    status.className = `document-status ${sourceMissing || item.processing_unconfirmed ? "review" : documentStatusClass(item.status)}`;
    status.textContent = sourceMissing ? "Arquivo ausente"
      : item.processing_unconfirmed ? "Situação não confirmada" : item.status;
    if (sourceMissing) {
      status.title = "O registro foi preservado, mas o arquivo original não está disponível. Não é possível consultá-lo como fonte válida.";
    } else if (item.processing_unconfirmed) {
      status.title = "Esta instância não consegue confirmar se a indexação está ativa em outro processo ou foi interrompida.";
    } else if (item.error || item.processing?.error) status.title = item.error || item.processing.error;
    statusCell.append(status);

    const indexCell = document.createElement("td");
    indexCell.className = "document-index";
    const chunks = document.createElement("strong");
    chunks.textContent = `${item.chunk_count || 0} trechos`;
    const updated = document.createElement("span");
    updated.textContent = sourceMissing
      ? "Arquivo de origem indisponível · histórico preservado"
      : documentProcessingText(item) || item.updated_at || (item.managed ? "Aguardando indexacao" : "Indice existente");
    indexCell.append(chunks, updated);

    const actionsCell = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "document-row-actions";
    if (canWithdrawDocument(item)) {
      actions.append(
        documentActionButton({
          icon: svg.close,
          label: `Retirar ${item.title} da fila`,
          handler: () => cancelDocumentProcessing(item),
        }),
      );
    }
    if (canInterruptDocument(item)) {
      actions.append(
        documentActionButton({
          icon: svg.close,
          label: `Interromper processamento de ${item.title}`,
          handler: () => interruptDocumentProcessing(item),
        }),
      );
    }
    if (canRecoverDocument(item)) {
      actions.append(
        documentActionButton({
          icon: svg.reindex,
          label: `Revisar processamento de ${item.title}`,
          disabled: Boolean(state.documentRecoveryRequest),
          handler: () => recoverDocument(item),
        }),
      );
    }
    if (canReconcileDocument(item)) {
      actions.append(
        documentActionButton({
          icon: svg.reindex,
          label: `Revisar conclusão de ${item.title}`,
          disabled: Boolean(state.documentRecoveryRequest),
          handler: () => reconcileDocumentCompletion(item),
        }),
      );
    }
    if (item.file_available) {
      actions.append(
        documentActionButton({
          icon: svg.download,
          label: `Baixar ${item.filename}`,
          handler: () => downloadDocument(item),
        }),
      );
    }
    if (item.managed && item.file_available) {
      actions.append(
        documentActionButton({
          icon: svg.reindex,
          label: `Reindexar ${item.title}`,
          disabled: item.status === "Processando",
          handler: () => reindexDocument(item),
        }),
      );
    }
    actions.append(
      documentActionButton({
        icon: svg.trash,
        label: `Excluir ${item.title}`,
        className: "delete-action",
        handler: () => deleteDocument(item),
      }),
    );
    actionsCell.append(actions);
    row.append(titleCell, metadataCell, statusCell, indexCell, actionsCell);
    elements.documentsList.append(row);
  }
}

function refreshDocumentsIfIdle() {
  return loadDocuments({ ifIdle: true });
}

async function loadDocuments({ ifIdle = false } = {}) {
  if (!state.documentsVisible) return;
  if (state.documentLoad) {
    if (!ifIdle) state.documentLoad.refresh = true;
    return state.documentLoad.promise;
  }
  const flight = { refresh: false, promise: null, controller: null };
  state.documentLoad = flight;
  flight.promise = (async () => {
    do {
      flight.refresh = false;
      const sequence = state.documentLoadSequence = Number(state.documentLoadSequence || 0) + 1;
      const controller = flight.controller = new AbortController();
      let timedOut = false;
      const timeout = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, 30_000);
      try {
        const data = await api("/documents", { signal: controller.signal });
        if (state.documentLoad !== flight || sequence !== state.documentLoadSequence || !state.documentsVisible) return;
        // api() can turn an aborted JSON body into an empty object.
        if (timedOut) throw new Error("Catalog request timed out");
        if (flight.refresh) continue;
        const currentJobs = new Map(state.documentItems.map(item => [item.id, item.processing]));
        state.documentRecoveryEnabled = data.recovery_enabled === true;
        state.documentCompletionEnabled = data.completion_reconciliation_enabled === true;
        state.documentItems = (data.items || []).map(item => ({
          ...item,
          processing: item.processing_unconfirmed ? null : newestDocumentJob(currentJobs.get(item.id), item.processing),
        }));
        renderDocuments();
      } catch (error) {
        if (state.documentLoad !== flight || sequence !== state.documentLoadSequence || !state.documentsVisible) return;
        if (!flight.refresh) showToast(timedOut
          ? "Documentos: a consulta demorou além do limite. Tente atualizar novamente."
          : `Documentos: ${error.message}`, "error");
      } finally {
        clearTimeout(timeout);
        flight.controller = null;
      }
    } while (flight.refresh && state.documentLoad === flight && state.documentsVisible);
  })().finally(() => {
    if (state.documentLoad === flight) state.documentLoad = null;
  });
  return flight.promise;
}

function openDocumentsDialog() {
  state.documentFiles = [];
  elements.documentsForm.reset();
  renderSelectedDocuments();
  elements.documentsDialog.showModal();
}

function renderSelectedDocuments() {
  elements.selectedDocumentList.replaceChildren();
  elements.selectedDocumentList.hidden = state.documentFiles.length === 0;
  for (const [index, file] of state.documentFiles.entries()) {
    const row = document.createElement("div");
    row.className = "selected-document-item";
    const name = document.createElement("span");
    name.textContent = file.name;
    const details = document.createElement("span");
    details.textContent = formatFileSize(file.size);
    const remove = document.createElement("button");
    remove.className = "icon-button compact";
    remove.type = "button";
    remove.setAttribute("aria-label", `Remover ${file.name}`);
    remove.innerHTML = svg.close;
    remove.addEventListener("click", () => {
      state.documentFiles.splice(index, 1);
      renderSelectedDocuments();
    });
    row.append(name, details, remove);
    elements.selectedDocumentList.append(row);
  }
}

function selectDocumentFiles(fileList) {
  for (const file of Array.from(fileList || [])) {
    const duplicate = state.documentFiles.some(
      (current) => current.name === file.name && current.size === file.size,
    );
    if (!duplicate) state.documentFiles.push(file);
  }
  elements.documentsFiles.value = "";
  renderSelectedDocuments();
}

async function uploadDocuments(event) {
  event.preventDefault();
  if (!state.documentFiles.length) {
    showToast("Selecione ao menos um documento.", "error");
    return;
  }
  const files = [...state.documentFiles];
  elements.documentsUpload.disabled = true;
  try {
    for (const [index, file] of files.entries()) {
      elements.documentsUpload.textContent = `Enviando ${index + 1} de ${files.length}`;
      await api("/documents/upload", {
        method: "POST",
        headers: {
          "X-Celsius-Filename": encodeURIComponent(file.name),
          "X-Celsius-Document-Type": encodeURIComponent(elements.documentsType.value),
          "X-Celsius-Category": encodeURIComponent(elements.documentsCategory.value.trim()),
          "X-Celsius-Origin": encodeURIComponent(elements.documentsOrigin.value.trim()),
          "X-Celsius-Responsible": encodeURIComponent(elements.documentsResponsible.value.trim()),
        },
        body: file,
      });
    }
    elements.documentsDialog.close();
    state.documentFiles = [];
    await loadDocuments();
    showToast(`${files.length} ${files.length === 1 ? "documento enviado" : "documentos enviados"} para indexacao.`);
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.documentsUpload.disabled = false;
    elements.documentsUpload.textContent = "Importar e indexar";
  }
}

async function searchKnowledge(event) {
  event.preventDefault();
  const query = elements.knowledgeSearchInput.value.trim();
  if (!query) return;
  elements.knowledgeSearchButton.disabled = true;
  elements.knowledgeSearchButton.textContent = "Pesquisando";
  try {
    const data = await api(`/documents/search?query=${encodeURIComponent(query)}&top_k=6`);
    elements.knowledgeResultsList.replaceChildren();
    if (!(data.items || []).length) {
      const empty = document.createElement("div");
      empty.className = "knowledge-result";
      empty.textContent = "Nenhum trecho relevante foi encontrado na base local.";
      elements.knowledgeResultsList.append(empty);
    } else {
      for (const result of data.items) {
        const item = document.createElement("div");
        item.className = "knowledge-result";
        item.textContent = result;
        elements.knowledgeResultsList.append(item);
      }
    }
    elements.knowledgeResults.hidden = false;
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.knowledgeSearchButton.disabled = false;
    elements.knowledgeSearchButton.textContent = "Pesquisar";
  }
}

function downloadDocument(item) {
  const link = document.createElement("a");
  link.href = `/api/v1/documents/${encodeURIComponent(item.id)}/file`;
  link.download = item.filename;
  document.body.append(link);
  link.click();
  link.remove();
}

async function recoverDocument(item) {
  if (!canRecoverDocument(item) || state.documentRecoveryRequest) return;
  const ownerId = state.currentUser.id;
  const flight = { controller: new AbortController() };
  const timeout = setTimeout(() => flight.controller.abort(), 30_000);
  state.documentRecoveryRequest = flight;
  const isCurrent = () => state.documentRecoveryRequest === flight && state.currentUser?.id === ownerId;
  renderDocuments();
  try {
    const path = `/documents/${encodeURIComponent(item.id)}/recovery`;
    const data = await api(path, { signal: flight.controller.signal });
    if (!isCurrent()) return;
    if (flight.controller.signal.aborted) throw new Error("Revisão interrompida. Atualize a lista antes de tentar novamente.");
    if (!window.confirm(`Tentar retomar a indexação de "${item.title}"? O arquivo original será preservado. Se houver outro processo ativo ou a origem tiver mudado, a recuperação será recusada.`)) return;
    if (!isCurrent()) return;
    const checkpoint = data.checkpoint;
    await api(path, { method: "POST", signal: flight.controller.signal, json: {
      expected_sha256: checkpoint.sha256,
      expected_source_claim_id: checkpoint.source_claim_id,
      expected_filename_claim_id: checkpoint.filename_claim_id,
      confirmed: true,
    } });
    if (!isCurrent()) return;
    if (flight.controller.signal.aborted) throw new Error("Não foi possível confirmar a recuperação. Atualize a lista antes de tentar novamente.");
    showToast("Recuperação solicitada. Acompanhe o processamento do documento.");
    await loadDocuments();
  } catch (error) {
    if (!isCurrent()) return;
    showToast(error.message, "error");
    await loadDocuments();
  } finally {
    clearTimeout(timeout);
    if (state.documentRecoveryRequest === flight) {
      state.documentRecoveryRequest = null;
      renderDocuments();
    }
  }
}

async function reconcileDocumentCompletion(item) {
  if (!canReconcileDocument(item) || state.documentRecoveryRequest) return;
  const ownerId = state.currentUser.id;
  const flight = { controller: new AbortController() };
  const timeout = setTimeout(() => flight.controller.abort(), 30_000);
  state.documentRecoveryRequest = flight;
  const isCurrent = () => state.documentRecoveryRequest === flight && state.currentUser?.id === ownerId;
  renderDocuments();
  try {
    const path = `/documents/${encodeURIComponent(item.id)}/completion`;
    const data = await api(path, { signal: flight.controller.signal });
    if (!isCurrent()) return;
    if (flight.controller.signal.aborted) throw new Error("Revisão interrompida. Atualize a lista antes de tentar novamente.");
    const checkpoint = data.checkpoint;
    if (!checkpoint || checkpoint.document_id !== item.id || typeof checkpoint.pending !== "boolean") {
      throw new Error("Não foi possível verificar a conclusão. Atualize a lista antes de tentar novamente.");
    }
    if (!checkpoint.pending) {
      showToast("A conclusão deste documento já está regularizada.");
      return;
    }
    if (!window.confirm(`Regularizar a conclusão de "${item.title}"? O índice já foi verificado. O arquivo será preservado e a análise não será repetida. Se houver processo ativo ou os dados mudarem, a operação será recusada.`)) return;
    if (!isCurrent() || flight.controller.signal.aborted) return;
    const result = await api(path, { method: "POST", signal: flight.controller.signal, json: {
      expected_sha256: checkpoint.sha256,
      expected_source_claim_id: checkpoint.source_claim_id,
      expected_filename_claim_id: checkpoint.filename_claim_id,
      expected_ledger_revision: checkpoint.ledger_revision,
      expected_index_digest: checkpoint.index_digest,
      confirmed: true,
    } });
    if (!isCurrent()) return;
    if (flight.controller.signal.aborted || result.completion?.document_id !== item.id
      || result.completion?.status !== "completed" || result.completion?.reindexed !== false) {
      throw new Error("Não foi possível confirmar a regularização. Atualize a lista antes de tentar novamente.");
    }
    showToast("Conclusão regularizada. A análise do documento foi preservada.");
    await loadDocuments();
  } catch (error) {
    if (!isCurrent()) return;
    showToast(error.message, "error");
    await loadDocuments();
  } finally {
    clearTimeout(timeout);
    if (state.documentRecoveryRequest === flight) {
      state.documentRecoveryRequest = null;
      renderDocuments();
    }
  }
}

async function reindexDocument(item) {
  try {
    await api(`/documents/${encodeURIComponent(item.id)}/reindex`, { method: "POST" });
    await loadDocuments();
    showToast("Reindexacao iniciada.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function cancelDocumentProcessing(item) {
  const job = item.processing;
  if (!canWithdrawDocument(item)) return;
  try {
    const result = await api(`/documents/jobs/${encodeURIComponent(job.id)}/cancel`, { method: "POST" });
    await loadDocuments();
    showToast(result.job?.status === "cancelled"
      ? "Retirado da fila. O arquivo original foi preservado."
      : "Este processamento já terminou.");
  } catch (error) {
    showToast(error.message, "error");
    await loadDocuments();
  }
}

async function interruptDocumentProcessing(item) {
  if (!canInterruptDocument(item)) return;
  try {
    const result = await api(`/documents/jobs/${encodeURIComponent(item.processing.id)}/cancel`, { method: "POST" });
    await loadDocuments();
    showToast(result.job?.status === "cancelling"
      ? "Interrupção solicitada. Aguarde a etapa atual terminar."
      : result.job?.status === "cancelled"
        ? "Processamento interrompido. O arquivo original foi preservado."
        : "Este processamento já terminou.");
  } catch (error) {
    showToast(error.message, "error");
    await loadDocuments();
  }
}

async function deleteDocument(item) {
  if (!window.confirm(`Excluir "${item.title}" da base local?`)) return;
  try {
    await api(`/documents/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadDocuments();
    showToast("Documento removido da base local.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function relationshipConfig(kind = state.relationshipKind) {
  const customers = kind === "customers";
  return customers
    ? {
        singular: "cliente",
        plural: "clientes",
        profileHeading: "Segmento",
        profileMetric: "com segmento",
      }
    : {
        singular: "fornecedor",
        plural: "fornecedores",
        profileHeading: "Categoria / produtos",
        profileMetric: "com categoria",
      };
}

function matchesRelationshipFilters(item) {
  const query = elements.relationshipsFilter.value.trim().toLocaleLowerCase("pt-BR");
  const status = elements.relationshipsStatusFilter.value;
  const haystack = Object.values(item).join(" ").toLocaleLowerCase("pt-BR");
  return (!query || haystack.includes(query)) && (!status || item.status === status);
}

function renderRelationshipMetrics() {
  const metrics = state.relationshipPage.metrics;
  elements.relationshipsTotal.textContent = String(metrics?.total ?? "—");
  elements.relationshipsActive.textContent = String(metrics?.active ?? "—");
  elements.relationshipsContactable.textContent = String(metrics?.contactable ?? "—");
  elements.relationshipsProfiled.textContent = String(metrics?.profiled ?? "—");
}

function renderRelationships() {
  const kind = state.relationshipKind;
  const config = relationshipConfig();
  const customers = state.relationshipKind === "customers";
  const page = state.relationshipPage;
  const items = [...state.relationshipItems];
  const pin = page.pin;
  if (page.loaded && pin && matchesRelationshipFilters(pin) &&
      !items.some((item) => item.id === pin.id)) items.push(pin);
  elements.relationshipsHeading.textContent = customers ? "Clientes" : "Fornecedores";
  elements.relationshipsSummary.textContent = page.loading ? "Consultando cadastros locais..."
    : page.error || (page.metrics ? `${page.metrics.total} ${config.plural} armazenados localmente`
      : "Cadastros locais");
  elements.relationshipsAdd.querySelector("span").textContent = `Novo ${config.singular}`;
  elements.relationshipsProfileHeading.textContent = config.profileHeading;
  elements.relationshipsProfiledLabel.textContent = config.profileMetric;
  renderRelationshipMetrics();
  elements.relationshipsView.setAttribute("aria-busy", String(page.loading));
  elements.relationshipsCancelRead.hidden = !page.loading;
  elements.relationshipsPrevious.disabled = page.loading || page.offset === 0;
  elements.relationshipsNext.disabled = page.loading || !page.hasMore;
  const count = state.relationshipItems.length;
  const range = count ? `${page.offset + 1}–${page.offset + count}` : "Nenhum resultado nesta página";
  elements.relationshipsPageLabel.textContent = page.loading ? "Carregando..." : page.error ||
    (page.loaded ? `${range}${page.filteredCount === null ? "" : ` de ${page.filteredCount}`}` : "");
  elements.relationshipsList.replaceChildren();
  elements.relationshipsEmpty.hidden = page.loading || items.length > 0;
  elements.relationshipsEmpty.querySelector("strong").textContent = page.error ? "Consulta interrompida"
    : page.metrics?.total === 0 ? "Nenhum cadastro ainda" : "Nenhum cadastro nesta página";
  elements.relationshipsEmpty.querySelector("span").textContent = page.error
    ? "Atualize para tentar novamente."
    : page.offset > 0 ? "Volte à página anterior ou ajuste os filtros." : "Crie um registro ou ajuste os filtros.";
  elements.relationshipsAdd.disabled = state.currentUser?.role === "viewer";

  for (const item of items) {
    const row = document.createElement("tr");
    if (pin && item.id === pin.id && !state.relationshipItems.some((entry) => entry.id === pin.id)) {
      row.className = "relationship-pinned";
    }

    const primaryCell = document.createElement("td");
    primaryCell.className = "relationship-primary";
    const name = document.createElement("strong");
    name.textContent = item.name;
    if (row.className === "relationship-pinned") name.textContent += " · salvo fora desta página";
    const documentText = document.createElement("span");
    documentText.textContent = item.document || "Documento nao informado";
    primaryCell.append(name, documentText);

    const contactCell = document.createElement("td");
    contactCell.className = "relationship-contact";
    const contact = document.createElement("strong");
    contact.textContent = item.contact || item.phone || "Sem contato principal";
    const channel = document.createElement("span");
    channel.textContent = item.email || item.phone || "Contato nao informado";
    contactCell.append(contact, channel);

    const profileCell = document.createElement("td");
    profileCell.className = "relationship-profile";
    const profile = document.createElement("strong");
    profile.textContent = customers
      ? item.segment || item.customer_type || "Sem segmento"
      : item.category || "Sem categoria";
    const detail = document.createElement("span");
    detail.textContent = customers
      ? item.responsible || item.address || "Sem responsavel interno"
      : item.products || item.payment_terms || "Produtos nao informados";
    profileCell.append(profile, detail);

    const statusCell = document.createElement("td");
    const status = document.createElement("span");
    status.className = `relationship-status${item.status === "Inativo" ? " inactive" : ""}`;
    status.textContent = item.status || "Ativo";
    statusCell.append(status);

    const actionsCell = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "relationship-row-actions";
    actions.append(
      documentActionButton({
        icon: svg.edit,
        label: `Editar ${item.name}`,
        handler: () => openRelationshipDialog(item, kind),
      }),
      documentActionButton({
        icon: svg.trash,
        label: `Excluir ${item.name}`,
        className: "delete-action",
        handler: () => deleteRelationship(item, kind),
      }),
    );
    actionsCell.append(actions);
    if (state.currentUser?.role === "viewer") {
      actions.querySelectorAll("button").forEach((button) => { button.disabled = true; });
    }
    row.append(primaryCell, contactCell, profileCell, statusCell, actionsCell);
    elements.relationshipsList.append(row);
  }
}

function relationshipViewActive(kind = state.relationshipKind) {
  return !state.relationshipAccessSuspended && state.activeView === kind &&
    (kind === "customers" ? state.customersVisible : state.suppliersVisible);
}

function refreshRelationshipsIfIdle() {
  // O polling não deve reiniciar uma leitura legítima a cada 15 segundos.
  if (!state.relationshipPage.loading) loadRelationships();
}

function invalidateRelationshipRead() {
  const page = state.relationshipPage;
  clearTimeout(page.timer);
  page.timer = null;
  page.sequence += 1;
  page.controller?.abort();
  page.controller = null;
  page.loading = false;
}

function resetRelationshipView() {
  invalidateRelationshipRead();
  Object.assign(state.relationshipPage, {
    offset: 0, hasMore: false, filteredCount: null, metrics: null, loaded: false,
    error: "", pin: null, legacy: false,
  });
  state.relationshipItems = [];
  elements.relationshipsFilter.value = "";
  elements.relationshipsStatusFilter.value = "";
  closeRelationshipDialog();
  renderRelationships();
}

function cancelRelationshipRead() {
  invalidateRelationshipRead();
  state.relationshipItems = [];
  Object.assign(state.relationshipPage, {
    hasMore: false, filteredCount: null, metrics: null, loaded: false,
    error: "Consulta cancelada.", pin: null,
  });
  renderRelationships();
}

function scheduleRelationshipSearch() {
  invalidateRelationshipRead();
  Object.assign(state.relationshipPage, {
    offset: 0, loading: true, loaded: false, error: "", pin: null, hasMore: false,
    metrics: null, filteredCount: null,
  });
  state.relationshipItems = [];
  renderRelationships();
  state.relationshipPage.timer = setTimeout(() => loadRelationships(), 200);
}

function legacyRelationshipView(data, kind, offset, limit) {
  const items = data.items || [];
  const filtered = items.filter(matchesRelationshipFilters);
  return {
    items: filtered.slice(offset, offset + limit), has_more: offset + limit < filtered.length,
    filtered_count: filtered.length,
    metrics: {
      total: items.length,
      active: items.filter((item) => (item.status || "Ativo") !== "Inativo").length,
      contactable: items.filter((item) => item.phone || item.email || item.contact).length,
      profiled: items.filter((item) => kind === "customers" ? item.segment : item.category).length,
    },
  };
}

async function loadRelationships({ offset = state.relationshipPage.offset } = {}) {
  const kind = state.relationshipKind;
  if (!relationshipViewActive(kind)) return;
  invalidateRelationshipRead();
  const page = state.relationshipPage;
  const sequence = page.sequence;
  const user = state.currentUser;
  const controller = new AbortController();
  Object.assign(page, {
    offset, controller, loading: true, loaded: false, error: "", metrics: null,
    hasMore: false, filteredCount: null,
  });
  state.relationshipItems = [];
  renderRelationships();
  const current = () => page.sequence === sequence && state.currentUser === user &&
    state.relationshipKind === kind && relationshipViewActive(kind) && !controller.signal.aborted;
  const params = new URLSearchParams({
    search: elements.relationshipsFilter.value.trim(), status: elements.relationshipsStatusFilter.value,
    limit: String(page.limit), offset: String(offset),
  });
  // A sequência protege também contra servidores que ignoram o abort do navegador.
  const deadline = setTimeout(() => {
    if (!current()) return;
    cancelRelationshipRead();
    page.error = "A consulta excedeu o prazo. Atualize para tentar novamente.";
    renderRelationships();
  }, 31000);
  try {
    let data;
    if (!page.legacy) {
      try {
        data = await api(`/${kind}/view?${params}`, { signal: controller.signal });
      } catch (error) {
        if (!current()) return;
        if (![404, 405].includes(error.status)) throw error;
        // Assets podem atualizar antes do reinício do servidor instalado.
        page.legacy = true;
      }
    }
    if (!current()) return;
    if (page.legacy) {
      const all = await api(`/${kind}`, { signal: controller.signal });
      if (!current()) return;
      data = legacyRelationshipView(all, kind, offset, page.limit);
    }
    if (!current()) return;
    state.relationshipItems = data.items || [];
    Object.assign(page, {
      metrics: data.metrics, hasMore: Boolean(data.has_more), loaded: true,
      filteredCount: data.filtered_count ?? null, loading: false,
    });
    renderRelationships();
  } catch (error) {
    if (!current()) return;
    state.relationshipItems = [];
    Object.assign(page, { loading: false, loaded: false, error: error.message, pin: null });
    renderRelationships();
    if (error.status === 403) closeRelationshipDialog();
  } finally {
    clearTimeout(deadline);
    if (page.sequence === sequence) {
      if (!current()) resetRelationshipView();
      else page.controller = null;
    }
  }
}

function closeRelationshipDialog() {
  state.relationshipDialogSequence += 1;
  state.relationshipDialogKind = "";
  elements.relationshipDialog.close();
  elements.relationshipForm.reset();
  elements.relationshipSave.disabled = false;
  elements.relationshipSave.textContent = "Salvar cadastro";
}

function openRelationshipDialog(item = null, kind = state.relationshipKind) {
  if (!relationshipViewActive(kind) || state.currentUser?.role === "viewer") return;
  closeRelationshipDialog();
  state.relationshipDialogKind = kind;
  const config = relationshipConfig(kind);
  const customers = kind === "customers";
  elements.relationshipForm.reset();
  elements.relationshipId.value = item?.id || "";
  elements.relationshipDialogTitle.textContent = `${item ? "Editar" : "Novo"} ${config.singular}`;
  elements.relationshipDialogSubtitle.textContent = customers
    ? "Dados comerciais locais que o Celsius pode consultar."
    : "Dados de fornecimento locais que o Celsius pode consultar.";
  document.querySelectorAll(".customer-field").forEach((field) => {
    field.hidden = !customers;
  });
  document.querySelectorAll(".supplier-field").forEach((field) => {
    field.hidden = customers;
  });
  if (item) {
    elements.relationshipName.value = item.name || "";
    elements.relationshipDocument.value = item.document || "";
    elements.relationshipStatus.value = item.status || "Ativo";
    elements.relationshipContact.value = item.contact || "";
    elements.relationshipPhone.value = item.phone || "";
    elements.relationshipEmail.value = item.email || "";
    elements.relationshipNotes.value = item.notes || "";
    elements.relationshipCustomerType.value = item.customer_type || "Outro";
    elements.relationshipSegment.value = item.segment || "";
    elements.relationshipResponsible.value = item.responsible || "";
    elements.relationshipAddress.value = item.address || "";
    elements.relationshipCategory.value = item.category || "";
    elements.relationshipLeadTime.value = item.lead_time_days || "";
    elements.relationshipProducts.value = item.products || "";
    elements.relationshipPaymentTerms.value = item.payment_terms || "";
  }
  elements.relationshipDialog.showModal();
  elements.relationshipName.focus();
}

async function saveRelationship(event) {
  event.preventDefault();
  const kind = state.relationshipDialogKind;
  if (!kind || !relationshipViewActive(kind) || elements.relationshipSave.disabled ||
      state.currentUser?.role === "viewer") return;
  const sequence = state.relationshipDialogSequence;
  const user = state.currentUser;
  const current = () => sequence === state.relationshipDialogSequence &&
    state.currentUser === user && relationshipViewActive(kind) && state.relationshipKind === kind;
  const customers = kind === "customers";
  const id = elements.relationshipId.value;
  const payload = {
    name: elements.relationshipName.value.trim(),
    document: elements.relationshipDocument.value.trim(),
    status: elements.relationshipStatus.value,
    contact: elements.relationshipContact.value.trim(),
    phone: elements.relationshipPhone.value.trim(),
    email: elements.relationshipEmail.value.trim(),
    notes: elements.relationshipNotes.value.trim(),
  };
  if (customers) {
    Object.assign(payload, {
      customer_type: elements.relationshipCustomerType.value,
      segment: elements.relationshipSegment.value.trim(),
      responsible: elements.relationshipResponsible.value.trim(),
      address: elements.relationshipAddress.value.trim(),
    });
  } else {
    Object.assign(payload, {
      category: elements.relationshipCategory.value.trim(),
      lead_time_days: elements.relationshipLeadTime.value.trim(),
      products: elements.relationshipProducts.value.trim(),
      payment_terms: elements.relationshipPaymentTerms.value.trim(),
    });
  }
  elements.relationshipSave.disabled = true;
  elements.relationshipSave.textContent = "Salvando";
  try {
    const data = await api(`/${kind}${id ? `/${encodeURIComponent(id)}` : ""}`, {
      method: id ? "PATCH" : "POST",
      json: payload,
    });
    if (!current()) return;
    closeRelationshipDialog();
    state.relationshipPage.pin = data.item || null;
    await loadRelationships();
    if (state.currentUser === user && relationshipViewActive(kind)) {
      showToast(`${relationshipConfig(kind).singular} salvo localmente.`);
    }
  } catch (error) {
    if (current()) {
      showToast(error.message, "error");
      if (error.status === 403) closeRelationshipDialog();
    }
  } finally {
    if (current()) {
      elements.relationshipSave.disabled = false;
      elements.relationshipSave.textContent = "Salvar cadastro";
    }
  }
}

async function deleteRelationship(item, kind = state.relationshipKind) {
  if (!relationshipViewActive(kind) || state.currentUser?.role === "viewer") return;
  const user = state.currentUser;
  const config = relationshipConfig(kind);
  if (!window.confirm(`Excluir o ${config.singular} "${item.name}"?`)) return;
  try {
    await api(`/${kind}/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    if (state.currentUser !== user || !relationshipViewActive(kind) || state.relationshipKind !== kind) return;
    if (state.relationshipPage.pin?.id === item.id) state.relationshipPage.pin = null;
    await loadRelationships();
    if (state.currentUser === user && relationshipViewActive(kind) && state.relationshipKind === kind) {
      showToast(`${config.singular} removido.`);
    }
  } catch (error) {
    if (state.currentUser === user && relationshipViewActive(kind)) showToast(error.message, "error");
  }
}

function inventoryHealthClass(health) {
  if (health === "Critico") return "critical";
  if (health === "Sem estoque") return "empty";
  if (health === "Acima do maximo") return "excess";
  return "";
}

function renderInventoryMetrics() {
  const items = state.inventoryItems;
  const units = items.reduce((total, item) => total + Number(item.quantity || 0), 0);
  const critical = items.filter((item) => item.needs_restock).length;
  const categories = new Set(items.map((item) => item.category).filter(Boolean)).size;
  elements.inventoryTotal.textContent = String(items.length);
  elements.inventoryUnits.textContent = String(units);
  elements.inventoryCritical.textContent = String(critical);
  elements.inventoryCategories.textContent = String(categories);
  elements.inventorySummary.textContent = `${items.length} itens · ${critical} precisam de reposicao`;
}

function matchesInventoryFilters(item) {
  const query = elements.inventoryFilter.value.trim().toLocaleLowerCase("pt-BR");
  const health = elements.inventoryHealthFilter.value;
  const haystack = `${item.name} ${item.category}`.toLocaleLowerCase("pt-BR");
  return (!query || haystack.includes(query)) && (!health || item.health === health);
}

function renderInventory() {
  renderInventoryMetrics();
  const items = state.inventoryItems.filter(matchesInventoryFilters);
  elements.inventoryList.replaceChildren();
  elements.inventoryEmpty.hidden = items.length > 0;
  for (const item of items) {
    const row = document.createElement("tr");
    const primaryCell = document.createElement("td");
    primaryCell.className = "inventory-primary";
    const name = document.createElement("strong");
    name.textContent = item.name;
    const category = document.createElement("span");
    category.textContent = item.category || "Sem categoria";
    primaryCell.append(name, category);

    const quantityCell = document.createElement("td");
    quantityCell.className = "inventory-quantity";
    const quantity = document.createElement("strong");
    quantity.textContent = `${item.quantity} un.`;
    const limits = document.createElement("span");
    limits.textContent = `Min. ${item.minimum} · Max. ${item.maximum}`;
    quantityCell.append(quantity, limits);

    const healthCell = document.createElement("td");
    const health = document.createElement("span");
    health.className = `stock-health ${inventoryHealthClass(item.health)}`.trim();
    health.textContent = item.health;
    healthCell.append(health);

    const locationCell = document.createElement("td");
    locationCell.className = "inventory-location";
    const location = document.createElement("strong");
    location.textContent = item.location_label;
    const updated = document.createElement("span");
    updated.textContent = item.updated_at || "Local";
    locationCell.append(location, updated);

    const actionsCell = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "inventory-row-actions";
    actions.append(
      documentActionButton({
        icon: svg.plus,
        label: `Registrar entrada de ${item.name}`,
        className: "movement-in",
        handler: () => openMovementDialog(item, "entrada"),
      }),
      documentActionButton({
        icon: svg.minus,
        label: `Registrar saida de ${item.name}`,
        className: "movement-out",
        disabled: item.quantity <= 0,
        handler: () => openMovementDialog(item, "saida"),
      }),
      documentActionButton({
        icon: svg.edit,
        label: `Editar ${item.name}`,
        handler: () => openInventoryDialog(item),
      }),
      documentActionButton({
        icon: svg.trash,
        label: `Excluir ${item.name}`,
        className: "delete-action",
        handler: () => deleteInventoryItem(item),
      }),
    );
    actionsCell.append(actions);
    row.append(primaryCell, quantityCell, healthCell, locationCell, actionsCell);
    elements.inventoryList.append(row);
  }
}

function renderInventoryMovements() {
  elements.inventoryMovementsList.replaceChildren();
  elements.inventoryMovementsEmpty.hidden = state.inventoryMovements.length > 0;
  for (const movement of state.inventoryMovements) {
    const row = document.createElement("tr");
    const dateCell = document.createElement("td");
    dateCell.textContent = movement.timestamp;
    const itemCell = document.createElement("td");
    itemCell.className = "movement-primary";
    const itemName = document.createElement("strong");
    itemName.textContent = movement.item_name;
    const itemId = document.createElement("span");
    itemId.textContent = `Item ${movement.item_id}`;
    itemCell.append(itemName, itemId);
    const typeCell = document.createElement("td");
    const type = document.createElement("span");
    type.className = `movement-type${movement.type === "saida" ? " output" : ""}`;
    type.textContent = `${movement.type === "saida" ? "Saida" : "Entrada"} de ${movement.quantity}`;
    typeCell.append(type);
    const balanceCell = document.createElement("td");
    balanceCell.textContent = `${movement.previous_quantity} → ${movement.new_quantity}`;
    row.append(dateCell, itemCell, typeCell, balanceCell);
    elements.inventoryMovementsList.append(row);
  }
}

function setInventoryMode(mode) {
  state.inventoryMode = mode === "movements" ? "movements" : "items";
  const movements = state.inventoryMode === "movements";
  elements.inventoryItemsPanel.hidden = movements;
  elements.inventoryMovementsPanel.hidden = !movements;
  elements.inventoryItemsTab.classList.toggle("active", !movements);
  elements.inventoryMovementsTab.classList.toggle("active", movements);
  elements.inventoryItemsTab.setAttribute("aria-selected", String(!movements));
  elements.inventoryMovementsTab.setAttribute("aria-selected", String(movements));
}

async function loadInventory() {
  if (!state.inventoryVisible) return;
  try {
    const [inventory, movements] = await Promise.all([
      api("/inventory"),
      api("/inventory-movements?limit=100"),
    ]);
    state.inventoryItems = inventory.items || [];
    state.inventoryMovements = movements.items || [];
    renderInventory();
    renderInventoryMovements();
  } catch (error) {
    showToast(`Estoque: ${error.message}`, "error");
  }
}

function openInventoryDialog(item = null) {
  elements.inventoryForm.reset();
  elements.inventoryId.value = item?.id || "";
  elements.inventoryDialogTitle.textContent = item ? "Editar item" : "Novo item";
  elements.inventoryQuantityField.hidden = Boolean(item);
  if (item) {
    elements.inventoryName.value = item.name;
    elements.inventoryCategory.value = item.category || "";
    elements.inventoryMinimum.value = String(item.minimum);
    elements.inventoryMaximum.value = String(item.maximum);
    elements.inventoryLocation.value = item.location || "";
  }
  elements.inventoryDialog.showModal();
  elements.inventoryName.focus();
}

async function saveInventoryItem(event) {
  event.preventDefault();
  const id = elements.inventoryId.value;
  const payload = {
    name: elements.inventoryName.value.trim(),
    category: elements.inventoryCategory.value.trim() || "Geral",
    minimum: Number(elements.inventoryMinimum.value),
    maximum: Number(elements.inventoryMaximum.value),
    location: elements.inventoryLocation.value,
  };
  if (!id) payload.quantity = Number(elements.inventoryQuantity.value);
  elements.inventorySave.disabled = true;
  elements.inventorySave.textContent = "Salvando";
  try {
    await api(`/inventory${id ? `/${encodeURIComponent(id)}` : ""}`, {
      method: id ? "PATCH" : "POST",
      json: payload,
    });
    elements.inventoryDialog.close();
    await loadInventory();
    showToast("Item de estoque salvo localmente.");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.inventorySave.disabled = false;
    elements.inventorySave.textContent = "Salvar item";
  }
}

function openMovementDialog(item, type) {
  elements.movementForm.reset();
  elements.movementItemId.value = item.id;
  elements.movementType.value = type;
  elements.movementDialogTitle.textContent = type === "saida" ? "Registrar saida" : "Registrar entrada";
  elements.movementItemName.textContent = `${item.name} · saldo atual: ${item.quantity}`;
  elements.movementQuantity.max = type === "saida" ? String(item.quantity) : "1000000000";
  elements.movementDialog.showModal();
  elements.movementQuantity.focus();
  elements.movementQuantity.select();
}

async function saveMovement(event) {
  event.preventDefault();
  const itemId = elements.movementItemId.value;
  elements.movementSave.disabled = true;
  elements.movementSave.textContent = "Registrando";
  try {
    await api(`/inventory/${encodeURIComponent(itemId)}/movements`, {
      method: "POST",
      json: {
        type: elements.movementType.value,
        quantity: Number(elements.movementQuantity.value),
      },
    });
    elements.movementDialog.close();
    await loadInventory();
    showToast("Movimentacao registrada no estoque.");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.movementSave.disabled = false;
    elements.movementSave.textContent = "Registrar movimentacao";
  }
}

async function deleteInventoryItem(item) {
  if (!window.confirm(`Excluir "${item.name}" e retira-lo do estoque?`)) return;
  try {
    await api(`/inventory/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadInventory();
    showToast("Item removido do estoque.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function parseLocalNumber(value) {
  let normalized = String(value || "").replace("R$", "").replace(/\s/g, "");
  if (normalized.includes(",")) normalized = normalized.replace(/\./g, "").replace(",", ".");
  const number = Number(normalized);
  return Number.isFinite(number) ? number : 0;
}

function displayCurrency(value) {
  if (!String(value || "").trim()) return "Nao informado";
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(parseLocalNumber(value));
}

function matchesProductFilters(item) {
  const query = elements.productsFilter.value.trim().toLocaleLowerCase("pt-BR");
  const type = elements.productsTypeFilter.value;
  const status = elements.productsStatusFilter.value;
  const haystack = `${item.code} ${item.name} ${item.category} ${item.default_supplier}`.toLocaleLowerCase("pt-BR");
  return (!query || haystack.includes(query)) && (!type || item.type === type) && (!status || item.status === status);
}

function renderProductMetrics() {
  const items = state.productItems;
  const margins = items.map((item) => item.margin_percent).filter((value) => value !== null);
  const average = margins.length ? margins.reduce((sum, value) => sum + value, 0) / margins.length : null;
  elements.productsTotal.textContent = String(items.length);
  elements.productsActive.textContent = String(items.filter((item) => item.status === "Ativo").length);
  elements.productsProducts.textContent = String(items.filter((item) => item.type === "Produto").length);
  elements.productsServices.textContent = String(items.filter((item) => item.type === "Servico").length);
  elements.productsMargin.textContent = average === null ? "--" : `${average.toFixed(1)}%`;
  elements.productsSummary.textContent = `${items.length} ofertas no catalogo comercial local`;
}

function renderProducts() {
  renderProductMetrics();
  const items = state.productItems.filter(matchesProductFilters);
  elements.productsList.replaceChildren();
  elements.productsEmpty.hidden = items.length > 0;
  for (const item of items) {
    const row = document.createElement("tr");
    const primaryCell = document.createElement("td");
    primaryCell.className = "product-primary";
    const name = document.createElement("strong");
    name.textContent = item.name;
    const code = document.createElement("span");
    code.textContent = item.code || "Sem codigo / SKU";
    primaryCell.append(name, code);
    const profileCell = document.createElement("td");
    profileCell.className = "product-profile";
    const type = document.createElement("strong");
    type.textContent = item.type;
    const category = document.createElement("span");
    category.textContent = item.category || item.unit || "Sem categoria";
    profileCell.append(type, category);
    const priceCell = document.createElement("td");
    priceCell.className = "product-price";
    const price = document.createElement("strong");
    price.textContent = displayCurrency(item.price);
    const cost = document.createElement("span");
    cost.textContent = `Custo: ${displayCurrency(item.cost)}`;
    priceCell.append(price, cost);
    const marginCell = document.createElement("td");
    marginCell.textContent = item.margin_percent === null ? "--" : `${item.margin_percent.toFixed(1)}%`;
    const statusCell = document.createElement("td");
    const status = document.createElement("span");
    status.className = `product-status${item.status === "Inativo" ? " inactive" : ""}`;
    status.textContent = item.status;
    statusCell.append(status);
    const actionsCell = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "product-row-actions";
    actions.append(
      documentActionButton({icon: svg.edit, label: `Editar ${item.name}`, handler: () => openProductDialog(item)}),
      documentActionButton({icon: svg.trash, label: `Excluir ${item.name}`, className: "delete-action", handler: () => deleteProduct(item)}),
    );
    actionsCell.append(actions);
    row.append(primaryCell, profileCell, priceCell, marginCell, statusCell, actionsCell);
    elements.productsList.append(row);
  }
}

async function loadProducts() {
  if (!state.productsVisible) return;
  try {
    const data = await api("/products-services");
    state.productItems = data.items || [];
    renderProducts();
  } catch (error) {
    showToast(`Produtos e servicos: ${error.message}`, "error");
  }
}

function openProductDialog(item = null) {
  elements.productForm.reset();
  elements.productId.value = item?.id || "";
  elements.productDialogTitle.textContent = item ? "Editar produto ou servico" : "Novo produto ou servico";
  if (item) {
    elements.productCode.value = item.code || "";
    elements.productType.value = item.type || "Produto";
    elements.productName.value = item.name;
    elements.productCategory.value = item.category || "";
    elements.productUnit.value = item.unit || "";
    elements.productPrice.value = item.price || "";
    elements.productCost.value = item.cost || "";
    elements.productDefaultSupplier.value = item.default_supplier || "";
    elements.productStatus.value = item.status || "Ativo";
    elements.productNotes.value = item.notes || "";
  }
  elements.productDialog.showModal();
  elements.productName.focus();
}

async function saveProduct(event) {
  event.preventDefault();
  const id = elements.productId.value;
  const payload = {
    code: elements.productCode.value.trim(),
    name: elements.productName.value.trim(),
    type: elements.productType.value,
    category: elements.productCategory.value.trim(),
    unit: elements.productUnit.value.trim(),
    price: elements.productPrice.value.trim(),
    cost: elements.productCost.value.trim(),
    default_supplier: elements.productDefaultSupplier.value.trim(),
    status: elements.productStatus.value,
    notes: elements.productNotes.value.trim(),
  };
  elements.productSave.disabled = true;
  elements.productSave.textContent = "Salvando";
  try {
    await api(`/products-services${id ? `/${encodeURIComponent(id)}` : ""}`, {
      method: id ? "PATCH" : "POST",
      json: payload,
    });
    elements.productDialog.close();
    await loadProducts();
    showToast("Cadastro comercial salvo localmente.");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    elements.productSave.disabled = false;
    elements.productSave.textContent = "Salvar cadastro";
  }
}

async function deleteProduct(item) {
  if (!window.confirm(`Excluir "${item.name}" do catalogo comercial?`)) return;
  try {
    await api(`/products-services/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadProducts();
    showToast("Cadastro removido do catalogo.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function workflowPrimaryCell(title, subtitle = "") {
  const cell = document.createElement("td");
  cell.className = "workflow-primary";
  const strong = document.createElement("strong");
  strong.textContent = title;
  const span = document.createElement("span");
  span.textContent = subtitle || "Sem informacao complementar";
  cell.append(strong, span);
  return cell;
}

function workflowTextCell(primary, secondary = "") {
  const cell = document.createElement("td");
  cell.className = "workflow-detail";
  const strong = document.createElement("strong");
  strong.textContent = primary || "Nao informado";
  const span = document.createElement("span");
  span.textContent = secondary || "";
  cell.append(strong, span);
  return cell;
}

function workflowStatusCell(label, tone = "") {
  const cell = document.createElement("td");
  const badge = document.createElement("span");
  badge.className = `workflow-status ${tone}`.trim();
  badge.textContent = label;
  cell.append(badge);
  return cell;
}

function workflowActions(...buttons) {
  const cell = document.createElement("td");
  const wrap = document.createElement("div");
  wrap.className = "workflow-row-actions";
  wrap.append(...buttons);
  cell.append(wrap);
  return cell;
}

const retentionState = { requestId: 0, controller: null, timeout: null, offset: 0, user: null };

function cancelRetentionRequest() {
  retentionState.requestId += 1;
  if (retentionState.controller) retentionState.controller.abort();
  if (retentionState.timeout !== null) window.clearTimeout(retentionState.timeout);
  retentionState.controller = null;
  retentionState.timeout = null;
  elements.retentionSubmit.disabled = false;
  elements.retentionPrev.disabled = true;
  elements.retentionNext.disabled = true;
}

function closeRetentionPreview() {
  cancelRetentionRequest();
  if (elements.retentionDialog.open) elements.retentionDialog.close();
  elements.retentionResults.replaceChildren();
  retentionState.user = null;
}

function openRetentionPreview() {
  if (state.currentUser?.role !== "admin" || !state.quotesVisible || state.activeView !== "quotes") return;
  closeRetentionPreview();
  retentionState.user = state.currentUser;
  retentionState.offset = 0;
  closeSidebar();
  elements.retentionForm.reset();
  elements.retentionStatus.textContent = "Informe um prazo hipotético. Nenhum arquivo será alterado.";
  elements.retentionPage.textContent = "Nenhuma página carregada";
  elements.retentionDialog.showModal();
  elements.retentionDays.focus();
}

function renderRetentionPreview(preview) {
  const results = elements.retentionResults;
  results.replaceChildren();
  const summary = document.createElement("p");
  const c = preview.counts;
  summary.textContent = `Lote: ${preview.items.length} documento(s). Revisar prazo: ${c.review_retention}; duplicatas: ${c.review_duplicate}; investigação: ${c.manual_investigation}; preservar: ${c.hold}.`;
  results.append(summary);
  const notice = document.createElement("p");
  notice.textContent = preview.truncated
    ? "Inventário parcial: os resultados NÃO representam todos os documentos."
    : "Lote verificado; isto NÃO autoriza exclusão.";
  results.append(notice);
  const list = document.createElement("ul");
  const labels = {
    review_retention: "Rever prazo",
    review_duplicate: "Rever duplicata",
    manual_investigation: "Investigar",
    hold: "Preservar",
  };
  for (const item of preview.items) {
    const line = document.createElement("li");
    const kind = item.format ? item.format.toUpperCase() : "Documento";
    const age = item.age_days === null ? "idade desconhecida" : `${item.age_days} dias`;
    line.textContent = `${kind} · ${item.status || "sem status"} · ${age} · ${labels[item.decision] || "Investigar"}`;
    list.append(line);
  }
  if (!preview.items.length) {
    const line = document.createElement("li");
    line.textContent = "Nenhum documento neste lote.";
    list.append(line);
  }
  results.append(list);
  const blocks = document.createElement("p");
  blocks.textContent = "Descarte bloqueado. Pendências: " + preview.missing_prerequisites.join("; ") + ".";
  results.append(blocks);
  elements.retentionPage.textContent = `Página ${Math.floor(preview.offset / preview.limit) + 1}`;
  elements.retentionPrev.disabled = preview.offset === 0;
  elements.retentionNext.disabled = preview.next_offset === null;
}

async function runRetentionPreview(offset) {
  if (state.currentUser?.role !== "admin" ||
      state.currentUser !== retentionState.user || !state.quotesVisible ||
      state.activeView !== "quotes" || !elements.retentionDialog.open) return;
  const raw = elements.retentionDays.value.trim();
  if (!/^\d{1,5}$/.test(raw) || Number(raw) < 1 || Number(raw) > 36500) {
    elements.retentionStatus.textContent = "Informe um prazo hipotético entre 1 e 36500 dias.";
    return;
  }
  cancelRetentionRequest();
  const requestId = retentionState.requestId;
  const user = retentionState.user;
  const controller = new AbortController();
  retentionState.controller = controller;
  retentionState.offset = offset;
  const isCurrent = () => retentionState.requestId === requestId &&
    retentionState.user === user && state.currentUser === user &&
    state.activeView === "quotes" && state.quotesVisible &&
    elements.retentionDialog.open;
  retentionState.timeout = window.setTimeout(() => controller.abort(), 31000);
  elements.retentionSubmit.disabled = true;
  elements.retentionStatus.textContent = "Simulando retenção local. Aguarde...";
  elements.retentionResults.replaceChildren();
  try {
    const data = await api("/quotes/exports/retention/preview", {
      method: "POST",
      json: {
        min_age_days: Number(raw),
        include_duplicate_review: elements.retentionDuplicates.checked,
        limit: 50, offset,
      },
      signal: controller.signal,
    });
    if (!isCurrent()) return;
    if (!data.preview || data.preview.execution_enabled !== false ||
        data.preview.can_apply !== false || data.preview.mode !== "simulation_only") {
      throw new Error("Resposta de simulação inválida ou execução indevida.");
    }
    renderRetentionPreview(data.preview);
    elements.retentionStatus.textContent = "Simulação concluída, sem alterações em documentos.";
  } catch (error) {
    if (isCurrent()) elements.retentionStatus.textContent =
      controller.signal.aborted ? "Simulação demorou demais; tente novamente." :
      `Não foi possível simular: ${error.message}`;
  } finally {
    if (retentionState.controller === controller) {
      window.clearTimeout(retentionState.timeout);
      retentionState.timeout = null;
      retentionState.controller = null;
      elements.retentionSubmit.disabled = false;
    }
  }
}

function renderQuotes() {
  const items = state.quoteItems;
  elements.quotesAdd.disabled = state.currentUser?.role === "viewer";
  elements.retentionOpen.hidden = state.currentUser?.role !== "admin";
  if (state.currentUser?.role !== "admin" && elements.retentionDialog.open) {
    closeRetentionPreview();
  }
  const approved = items.filter((item) => item.status === "Aprovado");
  const approvedValue = approved.reduce((sum, item) => sum + Number(item.value_number || 0), 0);
  elements.quotesTotal.textContent = String(items.length);
  elements.quotesSent.textContent = String(items.filter((item) => item.status === "Enviado").length);
  elements.quotesApproved.textContent = String(approved.length);
  elements.quotesValue.textContent = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(approvedValue);
  elements.quotesSummary.textContent = `${items.length} propostas · ${approved.length} aprovadas`;
  const query = elements.quotesFilter.value.trim().toLocaleLowerCase("pt-BR");
  const status = elements.quotesStatusFilter.value;
  const filtered = items.filter((item) => {
    const haystack = `${item.number} ${item.title} ${item.customer} ${item.responsible}`.toLocaleLowerCase("pt-BR");
    return (!query || haystack.includes(query)) && (!status || item.status === status);
  });
  elements.quotesList.replaceChildren();
  elements.quotesEmpty.hidden = filtered.length > 0;
  for (const item of filtered) {
    const row = document.createElement("tr");
    const statusLabel = item.expired ? "Validade vencida" : item.status;
    const tone = item.status === "Aprovado" ? "success" : item.expired ? "danger" : item.status === "Enviado" ? "info" : "";
    row.append(
      workflowPrimaryCell(item.title, item.number || "Numero automatico"),
      workflowTextCell(item.customer, item.responsible),
      workflowTextCell(displayCurrency(item.value), item.margin ? `Margem: ${item.margin}` : "Margem nao informada"),
      workflowTextCell(item.valid_until ? formatShortDate(item.valid_until) : "Sem validade", item.expired ? "Vencida" : ""),
      workflowStatusCell(statusLabel, tone),
      workflowActions(
        documentActionButton({ icon: svg.history, label: `Histórico de exportações de ${item.title}`, handler: () => showQuoteExportHistory(item) }),
        ...(state.currentUser?.role === "viewer" ? [] : [
          documentActionButton({ icon: svg.edit, label: `Editar ${item.title}`, handler: () => openQuoteDialog(item) }),
          documentActionButton({ icon: svg.trash, label: `Excluir ${item.title}`, className: "delete-action", handler: () => deleteQuote(item) }),
          ...(item.reconciled ? [
            documentActionButton({ icon: svg.download, label: `Exportar PDF de ${item.title}`, handler: () => exportQuote(item, "pdf") }),
            documentActionButton({ icon: svg.download, label: `Exportar DOCX de ${item.title}`, handler: () => exportQuote(item, "docx") }),
          ] : []),
        ]),
      ),
    );
    elements.quotesList.append(row);
  }
}

async function loadQuotes() {
  if (!state.quotesVisible || state.activeView !== "quotes") return;
  const seq = ++state.quoteLoadSequence;
  const user = state.currentUser;
  const current = () => seq === state.quoteLoadSequence &&
    user === state.currentUser && state.quotesVisible && state.activeView === "quotes";
  try {
    const data = await api("/quotes");
    if (!current()) return;
    state.quoteItems = data.items || [];
    renderQuotes();
  } catch (error) {
    if (current()) showToast(`Orcamentos: ${error.message}`, "error");
  }
}

function quotePriceCents(raw) {
  const value = String(raw || "").trim().replace(/^R\$/u, "").replace(/[ \u00a0]/gu, "");
  let normalized;
  if (/^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$/u.test(value)) {
    normalized = value.replace(/\./gu, "").replace(",", ".");
  } else if (/^\d+(?:[.,]\d{1,2})?$/u.test(value)) {
    normalized = value.replace(",", ".");
  } else throw new Error("Preço inválido; use até dois centavos.");
  const [whole, fraction = ""] = normalized.split(".");
  const cents = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  if (cents > 100000000000n) throw new Error("Preço unitário excede o limite.");
  return cents;
}

function quoteQuantityUnits(raw) {
  const value = String(raw || "").trim();
  if (!/^\d+(?:[.,]\d{1,3})?$/u.test(value)) throw new Error("Quantidade inválida.");
  const [whole, fraction = ""] = value.replace(",", ".").split(".");
  const units = BigInt(whole) * 1000n + BigInt(fraction.padEnd(3, "0"));
  if (units <= 0n || units > 1000000000n) throw new Error("Quantidade fora do limite.");
  return units;
}

function quoteFormatCents(cents) {
  const value = cents.toString().padStart(3, "0");
  const integer = value.slice(0, -2).replace(/\B(?=(\d{3})+(?!\d))/gu, ".");
  return `R$ ${integer},${value.slice(-2)}`;
}

function quoteCollectLines() {
  const rows = state.quoteEditor.rows;
  if (!rows.length || rows.length > 100) throw new Error("Informe entre 1 e 100 itens.");
  let grand = 0n;
  const lines = rows.map(({ description, quantity, price }) => {
    const label = description.value.trim();
    if (!label || label.length > 180) throw new Error("Informe a descrição do item.");
    const qty = quoteQuantityUnits(quantity.value);
    const unitCents = quotePriceCents(price.value);
    const subtotal = (qty * unitCents + 500n) / 1000n;
    grand += subtotal;
    if (grand > 100000000000000n) throw new Error("Total acima do limite permitido.");
    return {
      description: label, quantity: quantity.value.trim().replace(",", "."),
      unit_price: `${unitCents / 100n}.${(unitCents % 100n).toString().padStart(2, "0")}`,
    };
  });
  return { lines, cents: grand };
}

function quoteUpdateTotal() {
  try {
    const total = quoteCollectLines();
    elements.quoteCalculatedTotal.textContent = quoteFormatCents(total.cents);
    elements.quoteValue.value = `${total.cents / 100n}.${(total.cents % 100n).toString().padStart(2, "0")}`;
    elements.quoteLinesError.hidden = true;
    return total;
  } catch (error) {
    elements.quoteCalculatedTotal.textContent = "Itens pendentes";
    elements.quoteValue.value = "";
    elements.quoteLinesError.textContent = error.message;
    elements.quoteLinesError.hidden = false;
    return null;
  }
}

function quoteAddRow(item = {}) {
  if (state.quoteEditor.rows.length >= 100) return;
  const container = document.createElement("div");
  container.className = "quote-line-row";
  function field(label, text, length) {
    const wrapper = document.createElement("label");
    wrapper.textContent = label;
    const input = document.createElement("input");
    input.type = "text";
    input.maxLength = length;
    input.value = text;
    input.addEventListener("input", quoteUpdateTotal);
    wrapper.append(input);
    container.append(wrapper);
    return input;
  }
  const description = field("Descrição", item.description || "", 180);
  const quantity = field("Quantidade", item.quantity || "1", 24);
  const price = field("Preço unitário", item.unit_price || "", 60);
  const remove = document.createElement("button");
  remove.type = "button"; remove.className = "secondary-command";
  remove.textContent = "Remover";
  remove.addEventListener("click", () => {
    state.quoteEditor.rows = state.quoteEditor.rows.filter((row) => row.container !== container);
    container.remove(); quoteUpdateTotal();
  });
  container.append(remove);
  elements.quoteLinesList.append(container);
  state.quoteEditor.rows.push({ container, description, quantity, price });
  quoteUpdateTotal();
}

function quoteToggleStructured() {
  const enabled = elements.quoteStructured.checked;
  elements.quoteLinesPanel.hidden = !enabled;
  elements.quoteValue.readOnly = enabled;
  if (enabled) {
    if (!state.quoteEditor.rows.length) quoteAddRow();
    else quoteUpdateTotal();
  } else {
    state.quoteEditor.rows = [];
    elements.quoteLinesList.replaceChildren();
    elements.quoteValue.value = state.quoteEditor.previousValue || "";
  }
}

function resetQuoteEditor() {
  const history = document.querySelector("#quote-export-history-dialog");
  if (history) {
    if (history.open) history.close();
    history.remove();
  }
  state.quoteDialogSequence += 1;
  state.quoteEditor = { rows: [], revision: null, user: null, previousValue: "" };
  elements.quoteStructured.checked = false;
  elements.quoteStructured.disabled = false;
  elements.quoteLinesPanel.hidden = true;
  elements.quoteValue.readOnly = false;
  elements.quoteLinesList.replaceChildren();
  elements.quoteLinesError.hidden = true;
  elements.quoteSave.disabled = false;
  if (elements.quoteDialog.open) elements.quoteDialog.close();
}

function openQuoteDialog(item = null) {
  if (state.currentUser?.role === "viewer" || !state.quotesVisible || state.activeView !== "quotes") return;
  resetQuoteEditor();
  elements.quoteForm.reset();
  state.quoteEditor.user = state.currentUser;
  state.quoteEditor.revision = item?.revision ?? null;
  state.quoteEditor.previousValue = item?.value || "";
  elements.quoteId.value = item?.id || "";
  elements.quoteDialogTitle.textContent = item ? "Editar orcamento" : "Novo orcamento";
  if (item) {
    elements.quoteNumber.value = item.number || "";
    elements.quoteTitle.value = item.title;
    elements.quoteCustomer.value = item.customer || "";
    elements.quoteValidUntil.value = item.valid_until || "";
    elements.quoteValue.value = item.value || "";
    elements.quoteMargin.value = item.margin || "";
    elements.quoteResponsible.value = item.responsible || "";
    elements.quoteStatus.value = item.status || "Rascunho";
    elements.quoteItems.value = item.items || "";
    elements.quoteNotes.value = item.notes || "";
    if (item.reconciled) {
      elements.quoteStructured.checked = true;
      elements.quoteStructured.disabled = true;
      for (const line of item.line_items || []) quoteAddRow(line);
      quoteToggleStructured();
    }
  }
  elements.quoteDialog.showModal();
  elements.quoteTitle.focus();
}

async function saveQuote(event) {
  event.preventDefault();
  if (state.currentUser?.role === "viewer" || state.activeView !== "quotes" || !state.quotesVisible) return;
  const user = state.currentUser;
  const sequence = state.quoteDialogSequence;
  const current = () => user === state.currentUser && sequence === state.quoteDialogSequence &&
    state.activeView === "quotes" && elements.quoteDialog.open;
  const id = elements.quoteId.value;
  const payload = {
    number: elements.quoteNumber.value.trim(), title: elements.quoteTitle.value.trim(),
    customer: elements.quoteCustomer.value.trim(), valid_until: elements.quoteValidUntil.value,
    value: elements.quoteValue.value.trim(), margin: elements.quoteMargin.value.trim(),
    responsible: elements.quoteResponsible.value.trim(), status: elements.quoteStatus.value,
    items: elements.quoteItems.value.trim(), notes: elements.quoteNotes.value.trim(),
  };
  if (id) payload.revision = state.quoteEditor.revision;
  if (elements.quoteStructured.checked) {
    try {
      const total = quoteCollectLines();
      payload.line_items = total.lines;
      payload.value = `${total.cents / 100n}.${(total.cents % 100n).toString().padStart(2, "0")}`;
    } catch (error) {
      elements.quoteLinesError.textContent = error.message;
      elements.quoteLinesError.hidden = false;
      return;
    }
  }
  elements.quoteSave.disabled = true;
  elements.quoteSave.textContent = "Salvando";
  try {
    await api(`/quotes${id ? `/${encodeURIComponent(id)}` : ""}`, { method: id ? "PATCH" : "POST", json: payload });
    if (!current()) return;
    elements.quoteDialog.close();
    await loadQuotes();
    if (user === state.currentUser) showToast("Orcamento salvo localmente.");
  } catch (error) {
    if (current()) showToast(error.status === 409 ?
      "Orcamento alterado em outra sessao. Copie as edicoes e recarregue antes de salvar." :
      error.message, "error");
  } finally {
    if (sequence === state.quoteDialogSequence && user === state.currentUser) {
      elements.quoteSave.disabled = false;
      elements.quoteSave.textContent = "Salvar orcamento";
    }
  }
}

async function deleteQuote(item) {
  if (!window.confirm(`Excluir o orcamento "${item.title}"?`)) return;
  try {
    await api(`/quotes/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadQuotes();
    showToast("Orcamento removido.");
  } catch (error) { showToast(error.message, "error"); }
}

async function exportQuote(item, outputFormat) {
  if (!item.reconciled || state.currentUser?.role === "viewer" ||
      state.activeView !== "quotes") return;
  const user = state.currentUser;
  const revision = item.revision;
  const current = () => user === state.currentUser &&
    state.activeView === "quotes" && state.quotesVisible;
  try {
    const generated = await api(`/quotes/${encodeURIComponent(item.id)}/export`, {
      method: "POST", json: { output_format: outputFormat, revision },
    });
    if (!current()) return;
    const data = generated.export;
    if (!data || data.revision !== revision || data.format !== outputFormat) {
      throw new Error("Exportação não corresponde à proposta selecionada.");
    }
    const blob = await apiBinary(data.download_url.replace(/^\/api\/v1/, ""));
    if (!current()) return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    const number = String(item.number || "proposta").replace(/[^a-zA-Z0-9_-]/g, "-");
    link.download = `orcamento-${number}.${outputFormat}`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    if (current()) showToast("Proposta exportada com total reconciliado.");
  } catch (error) {
    if (current()) showToast(
      error.status === 409 ? "Orçamento atualizado em outra sessão. Recarregue antes de exportar." : error.message,
      "error"
    );
  }
}

const quoteExportStatuses = Object.freeze({
  current: "Atual e íntegro",
  stale_revision: "Versão anterior",
  stale_snapshot: "Fonte alterada sem nova revisão",
  orphan_quote: "Proposta excluída",
  missing_file: "Documento ausente",
  tampered: "Documento alterado",
  unreadable_file: "Arquivo ilegível",
  unsafe_link: "Caminho inseguro",
  unreconciled_source: "Fonte sem conciliação",
  requires_manual_verification: "Verificação manual necessária",
  invalid_manifest: "Manifesto inválido",
  untracked_document: "Documento sem manifesto",
  unsupported_policy: "Política futura desconhecida",
});

async function showQuoteExportHistory(item) {
  if (!state.quotesVisible || state.activeView !== "quotes") return;
  const user = state.currentUser;
  const current = () => user === state.currentUser &&
    state.quotesVisible && state.activeView === "quotes";
  try {
    const response = await api(`/quotes/${encodeURIComponent(item.id)}/exports/history?limit=50`);
    if (!current()) return;
    const history = response.history;
    const previous = document.querySelector("#quote-export-history-dialog");
    if (previous) {
      if (previous.open) previous.close();
      previous.remove();
    }
    const dialog = document.createElement("dialog");
    dialog.id = "quote-export-history-dialog";
    dialog.setAttribute("aria-label", "Histórico de documentos da proposta");
    dialog.style.maxWidth = "min(94vw, 700px)";
    dialog.style.maxHeight = "80vh";
    dialog.style.overflow = "auto";
    const heading = document.createElement("h2");
    heading.textContent = `Histórico de exportações — ${item.number || item.title}`;
    const policy = document.createElement("p");
    policy.textContent = "Retenção v1: preservar todos os documentos. Sem exclusão automática.";
    const list = document.createElement("ol");
    if (!history.items.length) {
      const empty = document.createElement("li");
      empty.textContent = "Nenhum documento exportado para esta conta.";
      list.append(empty);
    }
    for (const entry of history.items) {
      const row = document.createElement("li");
      const date = String(entry.created_at || "").slice(0, 19).replace("T", " ");
      const status = quoteExportStatuses[entry.status] || "Análise manual necessária";
      row.textContent = `${entry.format.toUpperCase()} · revisão ${entry.revision} · ${date} · ${status}`;
      if (entry.duplicate_of) row.textContent += " · conteúdo duplicado";
      list.append(row);
    }
    const more = document.createElement("p");
    if (history.truncated || history.next_offset !== null) {
      more.textContent = "Existem mais registros. Consulte o inventário paginado.";
    }
    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "Fechar";
    close.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    dialog.append(heading, policy, list, more, close);
    document.body.append(dialog);
    dialog.showModal();
  } catch (error) {
    if (current()) showToast(`Histórico indisponível: ${error.message}`, "error");
  }
}

function renderReports() {
  const items = state.reportItems;
  elements.reportsTotal.textContent = String(items.length);
  elements.reportsGenerated.textContent = String(items.filter((item) => item.status === "Gerado").length);
  elements.reportsPdf.textContent = String(items.filter((item) => item.format === "pdf").length);
  elements.reportsSources.textContent = String(new Set(items.map((item) => item.source).filter(Boolean)).size);
  elements.reportsSummary.textContent = `${items.length} arquivos e modelos registrados localmente`;
  const query = elements.reportsFilter.value.trim().toLocaleLowerCase("pt-BR");
  const format = elements.reportsFormatFilter.value;
  const filtered = items.filter((item) => {
    const haystack = `${item.title} ${item.source} ${item.indicator} ${item.type}`.toLocaleLowerCase("pt-BR");
    return (!query || haystack.includes(query)) && (!format || item.format === format);
  });
  elements.reportsList.replaceChildren();
  elements.reportsEmpty.hidden = filtered.length > 0;
  for (const item of filtered) {
    const row = document.createElement("tr");
    const actions = [];
    if (item.downloadable) {
      actions.push(documentActionButton({ icon: svg.download, label: `Baixar ${item.title}`, handler: () => downloadReport(item) }));
    }
    actions.push(documentActionButton({ icon: svg.trash, label: `Excluir ${item.title}`, className: "delete-action", handler: () => deleteReport(item) }));
    row.append(
      workflowPrimaryCell(item.title, item.type),
      workflowTextCell(item.source, item.period || "Periodo atual"),
      workflowTextCell(item.indicator || "Resumo operacional", item.periodicity),
      workflowTextCell((item.format || "--").toUpperCase(), item.updated_at),
      workflowStatusCell(item.status, item.status === "Gerado" ? "success" : ""),
      workflowActions(...actions),
    );
    elements.reportsList.append(row);
  }
}

async function loadReports() {
  if (!state.reportsVisible) return;
  try {
    const data = await api("/reports");
    state.reportItems = data.items || [];
    renderReports();
  } catch (error) { showToast(`Relatorios: ${error.message}`, "error"); }
}

function openReportDialog() {
  elements.reportForm.reset();
  elements.reportPeriod.value = "Atual";
  elements.reportDialog.showModal();
  elements.reportTitle.focus();
}

async function generateReport(event) {
  event.preventDefault();
  const payload = {
    title: elements.reportTitle.value.trim(), report_type: elements.reportType.value,
    period: elements.reportPeriod.value.trim(), source: elements.reportSource.value,
    indicator: elements.reportIndicator.value.trim(), periodicity: elements.reportPeriodicity.value,
    responsible: elements.reportResponsible.value.trim(), output_format: elements.reportFormat.value,
    notes: elements.reportNotes.value.trim(),
  };
  elements.reportGenerate.disabled = true;
  elements.reportGenerate.textContent = "Gerando localmente";
  try {
    const data = await api("/reports/generate", { method: "POST", json: payload });
    elements.reportDialog.close();
    await loadReports();
    showToast("Relatorio gerado. O arquivo esta pronto para baixar.");
    if (data.item?.downloadable) downloadReport(data.item);
  } catch (error) { showToast(error.message, "error"); }
  finally { elements.reportGenerate.disabled = false; elements.reportGenerate.textContent = "Gerar arquivo"; }
}

async function downloadReport(item) {
  try {
    const blob = await apiBinary(`/reports/${encodeURIComponent(item.id)}/download`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${item.title}.${item.format || "pdf"}`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) { showToast(error.message, "error"); }
}

async function deleteReport(item) {
  if (!window.confirm(`Excluir o relatorio "${item.title}" e seu arquivo local?`)) return;
  try {
    await api(`/reports/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadReports();
    showToast("Relatorio removido.");
  } catch (error) { showToast(error.message, "error"); }
}

function formatShortDate(value) {
  if (!value) return "Nao informado";
  const date = new Date(`${value.slice(0, 10)}T12:00:00`);
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat("pt-BR").format(date);
}

function renderCases() {
  const items = state.caseItems;
  elements.casesTotal.textContent = String(items.length);
  elements.casesOpen.textContent = String(items.filter((item) => !["Concluido", "Arquivado"].includes(item.status)).length);
  elements.casesDue.textContent = String(items.filter((item) => item.due_soon).length);
  elements.casesOverdue.textContent = String(items.filter((item) => item.overdue).length);
  elements.casesSummary.textContent = `${items.length} acompanhamentos · ${items.filter((item) => item.overdue).length} atrasados`;
  const query = elements.casesFilter.value.trim().toLocaleLowerCase("pt-BR");
  const priority = elements.casesPriorityFilter.value;
  const deadline = elements.casesDeadlineFilter.value;
  const filtered = items.filter((item) => {
    const haystack = `${item.title} ${item.customer} ${item.responsible} ${item.next_step}`.toLocaleLowerCase("pt-BR");
    const deadlineMatch = !deadline || (deadline === "overdue" && item.overdue) || (deadline === "due" && item.due_soon);
    return (!query || haystack.includes(query)) && (!priority || item.priority === priority) && deadlineMatch;
  });
  elements.casesList.replaceChildren();
  elements.casesEmpty.hidden = filtered.length > 0;
  for (const item of filtered) {
    const row = document.createElement("tr");
    const deadlineNote = item.overdue ? `${Math.abs(item.days_remaining)} dias em atraso` : item.due_soon ? `${item.days_remaining} dias restantes` : item.priority;
    row.append(
      workflowPrimaryCell(item.title, item.customer || item.type),
      workflowTextCell(formatShortDate(item.deadline), deadlineNote),
      workflowTextCell(item.responsible, item.priority),
      workflowTextCell(item.next_step, item.type),
      workflowStatusCell(item.overdue ? "Atrasado" : item.status, item.overdue ? "danger" : item.due_soon ? "warning" : item.status === "Concluido" ? "success" : ""),
      workflowActions(
        documentActionButton({ icon: svg.edit, label: `Editar ${item.title}`, handler: () => openCaseDialog(item) }),
        documentActionButton({ icon: svg.trash, label: `Excluir ${item.title}`, className: "delete-action", handler: () => deleteCase(item) }),
      ),
    );
    elements.casesList.append(row);
  }
}

async function loadCases() {
  if (!state.casesVisible) return;
  try {
    const data = await api("/cases-deadlines");
    state.caseItems = data.items || [];
    renderCases();
  } catch (error) { showToast(`Processos e prazos: ${error.message}`, "error"); }
}

function openCaseDialog(item = null) {
  elements.caseForm.reset();
  elements.caseId.value = item?.id || "";
  elements.caseDialogTitle.textContent = item ? "Editar processo ou prazo" : "Novo processo ou prazo";
  if (item) {
    elements.caseTitle.value = item.title; elements.caseCustomer.value = item.customer || "";
    elements.caseType.value = item.type || ""; elements.caseDeadline.value = item.deadline || "";
    elements.casePriority.value = item.priority || "Normal"; elements.caseResponsible.value = item.responsible || "";
    elements.caseStatus.value = item.status || "Novo"; elements.caseNextStep.value = item.next_step || "";
    elements.caseNotes.value = item.notes || "";
  }
  elements.caseDialog.showModal();
  elements.caseTitle.focus();
}

async function saveCase(event) {
  event.preventDefault();
  const id = elements.caseId.value;
  const payload = {
    title: elements.caseTitle.value.trim(), customer: elements.caseCustomer.value.trim(),
    case_type: elements.caseType.value.trim(), deadline: elements.caseDeadline.value,
    priority: elements.casePriority.value, responsible: elements.caseResponsible.value.trim(),
    status: elements.caseStatus.value, next_step: elements.caseNextStep.value.trim(), notes: elements.caseNotes.value.trim(),
  };
  elements.caseSave.disabled = true;
  elements.caseSave.textContent = "Salvando";
  try {
    await api(`/cases-deadlines${id ? `/${encodeURIComponent(id)}` : ""}`, { method: id ? "PATCH" : "POST", json: payload });
    elements.caseDialog.close(); await loadCases(); showToast("Acompanhamento salvo localmente.");
  } catch (error) { showToast(error.message, "error"); }
  finally { elements.caseSave.disabled = false; elements.caseSave.textContent = "Salvar acompanhamento"; }
}

async function deleteCase(item) {
  if (!window.confirm(`Excluir "${item.title}"?`)) return;
  try {
    await api(`/cases-deadlines/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadCases(); showToast("Acompanhamento removido.");
  } catch (error) { showToast(error.message, "error"); }
}

async function loadModels() {
  if (!elements.modelSelect) return;
  try {
    // Consultar o disco novamente em cada abertura; não incluir itens do catálogo
    // que ainda não podem executar. Novos GGUF entram sem reiniciar o Celsius.
    const data = await api("/models", { cache: "no-store" });
    const ready = (Array.isArray(data.items) ? data.items : [])
      .filter((model) => model && model.ready === true && model.installed !== false);
    const selected = state.modelId || localStorage.getItem("celsius-model-id") || "";
    const ids = new Set(ready.map((model) => model.id));
    const fragment = document.createDocumentFragment();
    const automatic = document.createElement("option");
    automatic.value = "";
    automatic.textContent = ready.length
      ? "Automático (modelos locais)"
      : "Nenhum modelo local disponível";
    fragment.appendChild(automatic);
    for (const model of ready) {
      const option = document.createElement("option");
      option.value = model.id;
      option.textContent = model.display_name || model.name || model.id;
      option.title = model.notes || model.role || "Modelo instalado no PC";
      fragment.appendChild(option);
    }
    elements.modelSelect.replaceChildren(fragment);
    state.modelId = ids.has(selected) ? selected : "";
    elements.modelSelect.value = state.modelId;
    // Manter acessível mesmo vazio para detectar novos downloads ao receber foco.
    elements.modelSelect.disabled = false;
    elements.modelSelect.title = ready.length
      ? `${ready.length} modelo(s) local(is) pronto(s). A lista é atualizada ao abrir.`
      : "Nenhum LLM pronto. Clique novamente para verificar novos downloads.";
  } catch (error) {
    elements.modelSelect.disabled = true;
    showToast(`Modelos: ${error.message}`, "error");
  }
}

async function loadAgentModes() {
  if (!elements.modeSelect) return;
  try {
    const data = await api("/agents/modes");
    state.agentModes = data.items || [];
    const workspace = state.productMode === "education" ? "education" : "business";
    const saved = workspace === "education"
      ? "escolar"
      : localStorage.getItem(agentModeStorageKey("business")) || localStorage.getItem("celsius-agent-mode") || data.default || "";
    const availableModes = state.agentModes.filter((item) => workspace === "education"
      ? item.id === "escolar" : item.id !== "escolar");
    elements.modeSelect.replaceChildren();
    for (const mode of availableModes) {
      const option = document.createElement("option");
      option.value = mode.id;
      option.textContent = mode.label;
      option.title = mode.summary;
      elements.modeSelect.append(option);
    }
    const known = availableModes.some((mode) => mode.id === saved);
    state.agentMode = known ? saved : workspace === "education" ? "escolar" : data.default || "assistente";
    if (workspace === "education" && state.agentModes.some((mode) => mode.id === "escolar")) {
      state.agentMode = "escolar";
    }
    elements.modeSelect.value = state.agentMode;
    localStorage.setItem(agentModeStorageKey(), state.agentMode || "assistente");
    loadConversations();
  } catch (error) {
    elements.modeSelect.disabled = true;
    showToast(`Modos: ${error.message}`, "error");
  }
  loadAgentHealth();
}

async function loadAgentHealth() {
  if (!elements.modeHealth) return;
  try {
    const data = await api("/agents/health");
    const decision = data.decision || {};
    state.agentHealth = decision;
    if (decision.state === "off") {
      elements.modeHealth.textContent = "";
      elements.modeHealth.title = "Camada de decisao desativada";
      elements.modeHealth.className = "";
      return;
    }
    const available = decision.state === "available";
    elements.modeHealth.textContent = available ? "Jev ok" : "Jev indisponivel";
    elements.modeHealth.className = available ? "health-ok" : "health-warn";
    elements.modeHealth.title = decision.detail || "";
  } catch {
    elements.modeHealth.textContent = "";
    elements.modeHealth.className = "";
  }
}

async function loadWorkAutonomyModules() {
  const container = elements.workAutonomyModules;
  if (!container) return;
  const workspace = chatWorkspace();
  const sequence = ++state.workModuleRequestSequence;
  try {
    const data = await api(`/chat/access-modules?workspace=${encodeURIComponent(workspace)}`);
    if (sequence !== state.workModuleRequestSequence || workspace !== chatWorkspace()) return;
    container.replaceChildren();
    if (!data.enabled || !(data.items || []).length) {
      state.workAvailableModules = [];
      container.textContent = "Arquivos anexados disponíveis. Acesso à biblioteca depende da configuração da conta.";
      state.workAccessModules = [];
      sessionStorage.removeItem(workModulesStorageKey(workspace));
      return;
    }
    const allowed = new Set((data.items || []).map(item => item.id));
    state.workAvailableModules = [...allowed];
    state.workAccessModules = state.workAccessModules.filter(id => allowed.has(id));
    sessionStorage.setItem(workModulesStorageKey(workspace), state.workAccessModules.join(","));
    syncWorkAutonomy();
    for (const item of data.items) {
      const label = document.createElement("label");
      label.className = "work-autonomy-module";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = item.id;
      checkbox.checked = state.workAccessModules.includes(item.id);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked && !state.workAccessModules.includes(item.id)) state.workAccessModules.push(item.id);
        else if (!checkbox.checked) state.workAccessModules = state.workAccessModules.filter(value => value !== item.id);
        sessionStorage.setItem(workModulesStorageKey(workspace), state.workAccessModules.join(","));
        syncWorkAutonomy();
      });
      const caption = document.createElement("span");
      caption.textContent = item.label;
      label.append(checkbox, caption);
      container.append(label);
    }
    syncWorkAutonomy();
  } catch (_error) {
    if (sequence !== state.workModuleRequestSequence || workspace !== chatWorkspace()) return;
    state.workAvailableModules = [];
    container.textContent = "Não foi possível consultar os módulos. Nenhum acesso adicional será enviado.";
    state.workAccessModules = [];
    sessionStorage.removeItem(workModulesStorageKey(workspace));
  }
}

function syncWorkAutonomy() {
  if (!elements.workAutonomy) return;
  if (!state.workMode) elements.workAutonomy.open = false;
  elements.workAutonomy.hidden = !state.workMode;
  for (const input of elements.workAutonomyMode?.querySelectorAll('input[name="work-approval-mode"]') || []) {
    input.checked = input.value === state.workApprovalMode;
  }
  const currentLabels = {
    ask: "Solicitar aprovação",
    approve_for_me: "Aprove por mim",
    full_access: "Acesso completo",
  };
  elements.workAutonomyCurrent.textContent = currentLabels[state.workApprovalMode];
  const fullAccess = state.workApprovalMode === "full_access";
  elements.workAutonomyCount.textContent = fullAccess
    ? `${state.workAvailableModules.length} módulo(s) disponíveis`
    : state.workAccessModules.length
      ? `${state.workAccessModules.length} selecionado(s)`
      : "Nenhum selecionado";
  for (const checkbox of elements.workAutonomyModules?.querySelectorAll('input[type="checkbox"]') || []) {
    checkbox.checked = fullAccess || state.workAccessModules.includes(checkbox.value);
    checkbox.disabled = fullAccess;
  }
  const descriptions = {
    ask: "Acesso aos anexos sem confirmação; alterações continuam pedindo aprovação.",
    approve_for_me: "Preenchimento de cópias de documentos sem interrupção. Ações críticas continuam protegidas.",
    full_access: chatWorkspace() === "education"
      ? "Autoriza leitura dos módulos educacionais desta conta. Dados empresariais permanecem fora do espaço escolar."
      : "Autoriza leitura de todos os módulos empresariais e memórias disponíveis à conta, além de algumas alterações reversíveis. Ações críticas continuam protegidas.",
  };
  elements.workAutonomyDescription.textContent = descriptions[state.workApprovalMode];
}

async function revokeWorkAutonomy() {
  state.workApprovalMode = "ask";
  state.workAccessModules = [];
  sessionStorage.setItem(workApprovalStorageKey(), state.workApprovalMode);
  sessionStorage.removeItem(workModulesStorageKey());
  syncWorkAutonomy();
  for (const checkbox of elements.workAutonomyModules?.querySelectorAll("input[type=checkbox]") || []) {
    checkbox.checked = false;
  }
  if (state.busy) await cancelResponse();
  const task = state.workTask;
  if (state.conversationId && task?.id && !["completed", "failed", "cancelled"].includes(task.status)) {
    try {
      const result = await api(`/agents/tasks/${encodeURIComponent(task.id)}/cancel?scope=${encodeURIComponent(state.conversationId)}`,
        { method: "POST" });
      if (["completed", "failed", "cancelled"].includes(result.status)) task.status = result.status;
      showToast(`Autonomia revogada. ${result.message || "Confira o estado atual da tarefa."}`);
      return;
    } catch (_error) {
      showToast("Modo redefinido. Confira a tarefa atual antes de retomar.", "error");
      return;
    }
  }
  showToast("Autonomia revogada.");
}

function toggleWorkMode() {
  state.workMode = !state.workMode;
  const toggle = elements.workModeToggle;
  const indicator = elements.workIndicator;
  localStorage.setItem("celsius-work-mode", String(state.workMode));

  if (state.workMode) {
    toggle.setAttribute("aria-pressed", "true");
    toggle.setAttribute("aria-label", "Desativar modo Work");
    toggle.classList.add("active");
    if (indicator) indicator.hidden = state.workAgents.length === 0;
    showToast("Work ativado. O Celsius mostrara o andamento da tarefa.");
  } else {
    toggle.setAttribute("aria-pressed", "false");
    toggle.setAttribute("aria-label", "Ativar modo Work");
    toggle.classList.remove("active");
    if (indicator) indicator.hidden = true;
    state.workAgents = [];
    updateWorkIndicator();
    if (!state.busy) elements.workActivity.hidden = true;
    showToast("Work desativado.");
  }
  syncWorkAutonomy();
  if (state.workMode) void loadWorkAutonomyModules();
}

function syncWorkModeUI() {
  if (!elements.workModeToggle) return;
  elements.workModeToggle.classList.toggle("active", state.workMode);
  elements.workModeToggle.setAttribute("aria-pressed", String(state.workMode));
  elements.workModeToggle.setAttribute("aria-label", state.workMode ? "Desativar modo Work" : "Ativar modo Work");
  elements.workIndicator.hidden = !state.workMode || state.workAgents.length === 0;
  if (!state.workMode && !state.busy) elements.workActivity.hidden = true;
  syncWorkAutonomy();
}

function updateWorkIndicator() {
  const indicator = elements.workIndicator;
  if (!indicator) return;

  if (state.workAgents.length > 0) {
    indicator.textContent = String(state.workAgents.length);
    indicator.hidden = false;
  } else {
    indicator.textContent = "";
    indicator.hidden = true;
  }
  renderWorkAgents();
}

const WORK_AGENT_LABELS = {
  executor: "Executor",
  documentos: "Documentos",
  estoque: "Estoque",
  pesquisador: "Pesquisa",
  desenvolvedor: "Desenvolvimento",
  assistente: "Coordenação",
};

const WORK_TOOL_LABELS = {
  pesquisar_web: "Pesquisando na web",
  pesquisar_google: "Consultando fontes",
  pesquisar_noticias: "Verificando noticias",
  navegar_web: "Lendo uma pagina",
  ler_arquivo: "Lendo arquivo",
  listar_arquivos: "Conferindo arquivos",
  processar_arquivo: "Analisando documento",
  criar_editar_arquivo: "Preparando arquivo",
  executar_codigo: "Executando verificacao local",
  gerar_relatorio_local: "Gerando relatorio",
  gerar_grafico: "Gerando visualizacao",
  listar_estoque: "Consultando estoque",
  buscar_item_estoque: "Buscando item no estoque",
};

function renderWorkAgents() {
  if (!elements.workAgentList) return;
  elements.workAgentList.replaceChildren();
  state.workAgents.forEach((agent, index) => {
      const chip = document.createElement("span");
      chip.className = "work-agent-chip";
      if (index === 0) chip.classList.add("lead");
      // The label comes from the server, so it is data, not markup.
      const mark = document.createElement("span");
      mark.setAttribute("aria-hidden", "true");
      mark.textContent = index === 0 ? "C" : "A";
      chip.append(mark, document.createTextNode(WORK_AGENT_LABELS[agent] || agent));
      elements.workAgentList.append(chip);
  });
}

function resetWorkActivity() {
  state.workActivity = [];
  state.workTaskId = "";
  state.workTask = null;
  state.workStartedAt = Date.now();
  state.workActivityExpanded = true;
  elements.workActivity.classList.remove("done", "failed", "collapsed", "approval-pending");
  elements.workActivityToggle.setAttribute("aria-expanded", "true");
  elements.workActivityToggle.setAttribute("aria-label", "Ocultar painel de execução");
  elements.workActivityToggle.title = "Ocultar painel de execução";
  elements.workActivityLabel.textContent = "Execução da tarefa";
  elements.workApprovalNotice.hidden = true;
  elements.workActivitySummary.textContent = "Preparando a tarefa";
  elements.workStop.hidden = false;
  elements.workDetailsButton.hidden = true;
  elements.workDetails.hidden = true;
  elements.workDetailsResult.textContent = "";
  elements.workActivity.hidden = false;
  elements.workTimeline.replaceChildren();
}

function renderWorkTask(task, verification = null) {
  if (!task || !elements.workDetails) return;
  state.workTask = task;
  state.workTaskId = task.id || state.workTaskId;
  elements.workDetailsStatus.textContent = friendlyTaskState(task.status);
  elements.workDetailsObjective.textContent = task.objective || "Objetivo da tarefa não informado.";
  elements.workDetailsPlan.textContent = `${Array.isArray(task.plan) ? task.plan.length : 0} etapas planejadas`;
  elements.workDetailsSteps.textContent = `${Array.isArray(task.steps) ? task.steps.length : 0} registradas`;
  const evidence = verification || task.verification || {};
  elements.workDetailsArtifacts.textContent = `${Number(evidence.artifact_count || 0)} arquivo(s) verificado(s)`;
  elements.workDetailsResult.textContent = task.result || task.error || "A tarefa ainda não produziu um resumo.";
  elements.workDetailsButton.hidden = false;
}

function renderWorkRun(run) {
  const agents = Array.isArray(run?.agents) ? run.agents : [];
  const requested = Array.isArray(run?.requested_agents) ? run.requested_agents : [];
  if (requested.length) {
    state.workAgents = requested;
    updateWorkIndicator();
  }
  renderWorkTask({
    id: run.id,
    status: run.status,
    objective: run.objective,
    plan: requested.map((id) => ({ agent: id })),
    steps: agents.map((agent) => ({
      tool: agent.label || agent.id,
      status: agent.status,
      result: agent.response || "",
    })),
    result: run.result || "",
    error: run.error || "",
    verification: {},
  });
}

function friendlyTaskState(status) {
  return ({
    completed: "Concluída",
    running: "Em andamento",
    waiting_confirmation: "Aguardando aprovação",
    awaiting_approval: "Aguardando aprovação",
    paused: "Pausada",
    cancelled: "Interrompida",
    failed: "Com erro",
  })[status] || "Registrada";
}

async function loadLatestWorkTask(attempt = 0) {
  if (!state.workMode || !state.conversationId) return;
  try {
    const conversationId = state.conversationId;
    const scope = encodeURIComponent(conversationId);
    const [taskList, runList] = await Promise.all([
      api(`/agents/tasks?scope=${scope}&limit=5`),
      api(`/agents/runs?scope=${scope}&limit=5`).catch(() => ({ items: [] })),
    ]);
    if (conversationId !== state.conversationId) return;
    const item = (taskList.items || [])[0];
    const run = (runList.items || [])[0];
    if (run && (!item || Number(run.updated || 0) >= Number(item.updated || 0))) {
      renderWorkRun(run);
      return;
    }
    if (!item) {
      if (attempt < 3) setTimeout(() => loadLatestWorkTask(attempt + 1), 450);
      return;
    }
    const detail = await api(`/agents/tasks/${encodeURIComponent(item.id)}?scope=${scope}`);
    if (conversationId !== state.conversationId) return;
    let verification = null;
    if (["completed", "failed", "cancelled"].includes(detail.task?.status)) {
      const evidence = await api(`/agents/tasks/${encodeURIComponent(item.id)}/artifacts?scope=${scope}`);
      verification = evidence;
    }
    if (conversationId !== state.conversationId) return;
    renderWorkTask(detail.task || item, verification);
  } catch (_error) {
    // A chat can finish before its durable task checkpoint is visible; the retry handles that race quietly.
    if (attempt < 3) setTimeout(() => loadLatestWorkTask(attempt + 1), 650);
  }
}

function toggleWorkTaskDetails() {
  const visible = elements.workDetails.hidden;
  elements.workDetails.hidden = !visible;
  elements.workDetailsButton.textContent = visible ? "Ocultar detalhes" : "Ver detalhes";
}

function friendlyWorkStatus(text) {
  const clean = String(text || "").trim();
  const toolMatch = clean.match(/executando\s+([\w-]+)/i);
  if (toolMatch) {
    const tool = toolMatch[1].replace(/[.]+$/, "");
    return WORK_TOOL_LABELS[tool] || "Usando ferramenta local";
  }
  if (/ativando agentes/i.test(clean)) return "Organizando os agentes";
  if (/anexo/i.test(clean)) return "Preparando os arquivos enviados";
  if (/consultando|pensando|modelo/i.test(clean)) return "Analisando o proximo passo";
  if (/interromp/i.test(clean)) return "Interrompendo com seguranca";
  return clean || "Trabalhando na tarefa";
}

function addWorkActivity(text, status = "running", detail = "") {
  if (!state.workMode || !elements.workActivity) return;
  const label = friendlyWorkStatus(text);
  const previous = state.workActivity.at(-1);
  if (previous?.label === label && previous.status === status) return;
  if (previous?.status === "running") previous.status = "completed";
  state.workActivity.push({ label, status, detail, at: Date.now() });
  if (state.workActivity.length > 8) state.workActivity.shift();
  renderWorkActivity();
}

function renderWorkActivity() {
  if (!elements.workActivity) return;
  elements.workActivity.hidden = false;
  elements.workTimeline.replaceChildren();
  state.workActivity.forEach((item) => {
    const row = document.createElement("li");
    row.className = `work-step ${item.status}`;
    const copy = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = item.label;
    const meta = document.createElement("span");
    meta.textContent = item.detail || (item.status === "running" ? "Em andamento" : item.status === "failed" ? "Com erro" : item.status === "cancelled" ? "Interrompida" : "Concluída");
    copy.append(title, meta);
    row.append(copy);
    elements.workTimeline.append(row);
  });
  const current = state.workActivity.at(-1);
  if (current) elements.workActivitySummary.textContent = current.label;
}

function finishWorkActivity(status) {
  if (!state.workMode || !elements.workActivity || elements.workActivity.hidden) return;
  const failed = status === "failed";
  const cancelled = status === "cancelled";
  const label = failed ? "A tarefa encontrou um problema" : cancelled ? "Tarefa interrompida" : "Pronto para revisar";
  if (state.workActivity.at(-1)?.status === "running") state.workActivity.at(-1).status = failed ? "failed" : cancelled ? "cancelled" : "completed";
  state.workActivity.push({ label, status: failed ? "failed" : cancelled ? "cancelled" : "completed", detail: "", at: Date.now() });
  elements.workActivity.classList.toggle("failed", failed);
  elements.workActivity.classList.toggle("done", !failed && !cancelled);
  elements.workActivityLabel.textContent = label;
  const seconds = Math.max(1, Math.round((Date.now() - state.workStartedAt) / 1000));
  elements.workStop.hidden = true;
  renderWorkActivity();
  elements.workActivitySummary.textContent = cancelled ? "O progresso foi preservado" : `Finalizado em ${seconds}s`;
  void loadLatestWorkTask();
}

function toggleWorkActivity() {
  state.workActivityExpanded = !state.workActivityExpanded;
  elements.workActivity.classList.toggle("collapsed", !state.workActivityExpanded);
  elements.workActivityToggle.setAttribute("aria-expanded", String(state.workActivityExpanded));
  elements.workActivityToggle.setAttribute("aria-label", state.workActivityExpanded ? "Ocultar painel de execução" : "Abrir painel de execução");
  elements.workActivityToggle.title = state.workActivityExpanded ? "Ocultar painel de execução" : "Abrir painel de execução";
}

function syncJarvisControls() {
  if (!elements.jarvisMicrophone) return;
  const recording = state.voiceInputRecording;
  elements.jarvisSound.setAttribute("aria-pressed", String(!!state.jarvisAmbientStream));
  elements.jarvisSound.disabled = state.jarvisAmbientPending || recording || state.voiceInputRequestPending;
  elements.jarvisSound.title = state.jarvisAmbientPending ? "Aguardando permissão do microfone"
    : state.jarvisAmbientStream ? "Parar reação ao som ambiente" : "Reagir ao som ambiente (microfone, sem enviar mensagens)";
  elements.jarvisMicrophone.disabled = !state.jarvisConversation && !recording && (state.busy || state.voiceInputBusy || state.voiceInputRequestPending);
  elements.jarvisMicrophone.setAttribute("aria-pressed", String(state.jarvisConversation || recording));
  const micLabel = state.jarvisConversation ? "Pausar conversa por voz" : "Retomar conversa por voz";
  elements.jarvisMicrophone.setAttribute("aria-label", micLabel);
  elements.jarvisMicrophone.title = micLabel;
  elements.jarvisSpeaker.setAttribute("aria-pressed", String(state.voiceEnabled));
  elements.jarvisSpeaker.setAttribute("aria-label", state.voiceEnabled ? "Desativar respostas por voz" : "Ativar respostas por voz");
  elements.jarvisInterrupt.disabled = !(state.jarvisConversation || state.busy || recording || state.voiceInputBusy || state.voiceInputRequestPending || state.jarvisAmbientStream || state.jarvisAmbientPending || state.currentAudio || state.speechPendingPlayback || state.jarvisMode === "speaking");
  if (state.jarvisMode === "idle") elements.jarvisStatus.textContent = state.voiceInputRequestPending ? "Ativando microfone…"
    : state.jarvisAmbientStream ? "Reagindo ao som ambiente" : state.jarvisConversation ? "Retomando escuta…" : "Pronto para conversar";
  elements.jarvisHint.textContent = state.voiceInputRequestPending || state.jarvisAmbientPending ? "Aguardando permissão do microfone"
    : state.voiceInputBargeIn ? "Pode falar para interromper o Jarvis"
    : recording ? state.jarvisConversation ? "Fale e faça uma pausa para enviar. Microfone para pausar." : "Toque novamente para enviar"
    : state.voiceInputBusy ? "Transcrevendo sua pergunta"
    : state.jarvisMode === "speaking" ? "Você pode interromper quando quiser"
    : state.busy ? "Você pode acompanhar ou interromper"
    : state.jarvisAmbientStream ? "Som ambiente local, sem enviar mensagens"
    : "Toque no microfone para falar";
}

function setJarvisMode(mode) {
  const labels = { idle: "Pronto para conversar", listening: "Ouvindo você", thinking: "Processando", speaking: "Falando com você", error: "Vamos tentar novamente" };
  state.jarvisMode = labels[mode] ? mode : "idle";
  elements.jarvisVisual.dataset.state = state.jarvisMode;
  elements.jarvisStatus.textContent = labels[state.jarvisMode];
  state.jarvisRenderer?.setMode(state.jarvisMode);
  syncJarvisControls();
  syncJarvisConversation();
  if (state.jarvisMode === "speaking" && state.jarvisEnabled && state.jarvisConversation &&
      !state.voiceInputRecording && !state.voiceInputRequestPending) {
    void startVoiceInput({jarvis:true, continuous:true, bargeIn:true});
  }
}

function pauseJarvisConversation() {
  state.jarvisConversation = false;
  window.clearTimeout(state.jarvisResumeTimer);
  state.jarvisResumeTimer = null;
  syncJarvisControls();
}

function jarvisVoiceBlocked() {
  return document.hidden || elements.appShell.hidden || state.activeView !== "chat" ||
    state.busy || state.voiceInputBusy || state.currentAudio || state.speechQueued ||
    state.speechPendingPlayback || window.CelsiusResponseActions?.isReading?.();
}

function syncJarvisConversation() {
  if (!state.jarvisEnabled || !state.jarvisConversation) return;
  if (jarvisVoiceBlocked()) {
    window.clearTimeout(state.jarvisResumeTimer); state.jarvisResumeTimer = null;
    // Nunca alimentar o reconhecimento com a resposta tocada nos alto-falantes.
    if (state.voiceInputRecording && state.jarvisMicrophoneOwned && !state.voiceInputBargeIn && !state.voiceInputInterrupted) cancelVoiceInput();
    return;
  }
  if (state.voiceInputRecording || state.voiceInputRequestPending || state.jarvisResumeTimer !== null) return;
  state.jarvisResumeTimer = window.setTimeout(() => {
    state.jarvisResumeTimer = null;
    if (state.jarvisEnabled && state.jarvisConversation && !jarvisVoiceBlocked() &&
        !state.voiceInputRecording && !state.voiceInputRequestPending) {
      void startVoiceInput({jarvis:true, continuous:true});
    }
  }, 600);
}

function toggleJarvisConversation() {
  if (state.jarvisConversation) {
    pauseJarvisConversation(); cancelVoiceInput();
    setVoiceInputStatus("Microfone pausado. Toque no microfone para retomar.");
  } else {
    state.jarvisConversation = true;
    setVoiceEnabled(true, false);
    if (!jarvisVoiceBlocked()) void startVoiceInput({jarvis:true, continuous:true});
    else syncJarvisConversation();
  }
}

function stopJarvisOutputMeter() {
  state.jarvisOutputAnalyser = null;
  state.jarvisOutputSamples = null;
  const context = state.jarvisOutputContext;
  state.jarvisOutputContext = null;
  if (context) context.close().catch(() => {});
}

function startJarvisOutputMeter(audio) {
  if (!audioVisualsNeeded() || !audio) return;
  const connect = () => {
    if (!audioVisualsNeeded() || (state.currentAudio !== audio && window.CelsiusResponseActions?.activeAudio?.() !== audio)) return;
    stopJarvisOutputMeter();
    const AudioEngine = window.AudioContext || window.webkitAudioContext;
    const capture = audio.captureStream || audio.mozCaptureStream;
    if (!AudioEngine || !capture) return;
    try {
      // Observa uma cópia da saída: o áudio original não é redirecionado pelo Orb.
      const stream = capture.call(audio);
      if (!stream.getAudioTracks().length) return;
      const context = new AudioEngine();
      state.jarvisOutputContext = context;
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      const source = context.createMediaStreamSource(stream);
      const silent = context.createGain();
      silent.gain.value = 0;
      source.connect(analyser); analyser.connect(silent); silent.connect(context.destination);
      state.jarvisOutputAnalyser = analyser;
      state.jarvisOutputSamples = new Float32Array(analyser.fftSize);
      if (context.state === "suspended") context.resume().catch(() => {});
    } catch (_error) { stopJarvisOutputMeter(); }
  };
  if (audio.paused) audio.addEventListener("playing", connect, { once: true });
  else connect();
}

function audioVisualsNeeded() {
  return !document.hidden && (state.jarvisEnabled || document.body.classList.contains("celsius-home"));
}

function syncAudioVisualMeter() {
  if (!audioVisualsNeeded()) { stopJarvisOutputMeter(); return; }
  const playing = state.currentAudio || window.CelsiusResponseActions?.activeAudio?.();
  if (playing && !state.jarvisOutputContext) startJarvisOutputMeter(playing);
}

function jarvisOutputRms() {
  if (!state.jarvisOutputAnalyser || !state.jarvisOutputSamples) return 0;
  state.jarvisOutputAnalyser.getFloatTimeDomainData(state.jarvisOutputSamples);
  return voiceInputRms(state.jarvisOutputSamples);
}

function jarvisAudioLevel() {
  if (state.voiceInputRecording) return state.jarvisAudioLevel;
  let level = 0;
  if (state.jarvisOutputAnalyser) {
    state.jarvisOutputAnalyser.getFloatTimeDomainData(state.jarvisOutputSamples);
    level = voiceInputRms(state.jarvisOutputSamples) * 8;
  }
  if (state.jarvisAmbientAnalyser) {
    state.jarvisAmbientAnalyser.getFloatTimeDomainData(state.jarvisAmbientSamples);
    level = Math.max(level, voiceInputRms(state.jarvisAmbientSamples) * 10);
  }
  return Math.min(1, level);
}

function stopJarvisAmbientSound() {
  state.jarvisAmbientGeneration += 1;
  state.jarvisAmbientPending = false;
  state.jarvisAmbientStream?.getTracks().forEach(track => track.stop());
  state.jarvisAmbientStream = null;
  const context = state.jarvisAmbientContext;
  state.jarvisAmbientContext = null;
  state.jarvisAmbientAnalyser = state.jarvisAmbientSamples = null;
  if (context) context.close().catch(() => {});
  syncJarvisControls();
}

async function toggleJarvisAmbientSound() {
  if (state.jarvisAmbientStream || state.jarvisAmbientPending) {
    stopJarvisAmbientSound();
    return;
  }
  if (state.jarvisConversation) { pauseJarvisConversation(); cancelVoiceInput(); }
  if (!state.jarvisEnabled || state.voiceInputRecording || state.voiceInputRequestPending) return;
  const AudioEngine = window.AudioContext || window.webkitAudioContext;
  if (!navigator.mediaDevices?.getUserMedia || !AudioEngine) {
    showToast("Este navegador não disponibilizou o microfone.", "error");
    return;
  }
  const generation = ++state.jarvisAmbientGeneration;
  state.jarvisAmbientPending = true;
  syncJarvisControls();
  try {
    // Esta captura apenas mede amplitude; não grava, transcreve ou envia o som.
    const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation:true}});
    if (generation !== state.jarvisAmbientGeneration || !state.jarvisEnabled || document.hidden) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    state.jarvisAmbientStream = stream;
    const context = new AudioEngine();
    state.jarvisAmbientContext = context;
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    const source = context.createMediaStreamSource(stream);
    const silent = context.createGain();
    silent.gain.value = 0;
    source.connect(analyser); analyser.connect(silent); silent.connect(context.destination);
    state.jarvisAmbientAnalyser = analyser;
    state.jarvisAmbientSamples = new Float32Array(analyser.fftSize);
    stream.getTracks().forEach(track => track.addEventListener("ended", () => {
      if (generation === state.jarvisAmbientGeneration) stopJarvisAmbientSound();
    }, {once:true}));
    if (context.state === "suspended") await context.resume();
  } catch (error) {
    if (generation === state.jarvisAmbientGeneration) {
      stopJarvisAmbientSound();
      showToast("Não foi possível usar o microfone para reagir ao som.", "error");
    }
  } finally {
    if (generation === state.jarvisAmbientGeneration) state.jarvisAmbientPending = false;
    syncJarvisControls();
  }
}

function setJarvisEnabled(enabled, {listen = true} = {}) {
  const opening = Boolean(enabled) && !state.jarvisEnabled;
  state.jarvisEnabled = Boolean(enabled);
  elements.jarvisToggle.checked = state.jarvisEnabled;
  elements.jarvisVisual.hidden = !state.jarvisEnabled;
  elements.jarvisControls.hidden = !state.jarvisEnabled;
  elements.chatStage.classList.toggle("jarvis-active", state.jarvisEnabled);
  // O fundo só é ativado por clique nesta abertura da página.
  localStorage.removeItem("celsius-jarvis-enabled");
  if (state.jarvisEnabled) {
    if (!state.jarvisRenderer && window.CelsiusJarvisOrb) {
      state.jarvisRenderer = window.CelsiusJarvisOrb.create(elements.jarvisCanvas, { sampleLevel: jarvisAudioLevel });
    }
    state.jarvisRenderer?.setMode(state.jarvisMode);
    state.jarvisRenderer?.setActive(true);
    const playing = state.currentAudio || window.CelsiusResponseActions?.activeAudio?.();
    if (playing) startJarvisOutputMeter(playing);
  } else {
    pauseJarvisConversation();
    state.jarvisRenderer?.setActive(false);
    stopJarvisOutputMeter();
    if (state.jarvisMicrophoneOwned) cancelVoiceInput();
    stopJarvisAmbientSound();
    if (state.jarvisVoiceBefore !== null) {
      const previous = state.jarvisVoiceBefore; state.jarvisVoiceBefore = null;
      setVoiceEnabled(previous, false);
    }
  }
  if (opening && listen) {
    state.jarvisVoiceBefore = state.voiceEnabled;
    state.jarvisConversation = true;
    setVoiceEnabled(true, false);
    if (state.voiceInputRecording) state.jarvisMicrophoneOwned = true;
    else if (!jarvisVoiceBlocked()) void startVoiceInput({jarvis:true, continuous:true});
    else syncJarvisConversation();
  }
  syncAudioVisualMeter();
  syncJarvisControls();
}

async function interruptJarvis() {
  pauseJarvisConversation();
  stopJarvisAmbientSound();
  cancelVoiceInput();
  stopSpeech();
  if (state.busy) await cancelResponse();
  else setJarvisMode("idle");
}

function nextSpeechChunk(force = false) {
  const text = state.speechBuffer.trim();
  if (!text) return "";
  if (force) {
    state.speechBuffer = "";
    return text;
  }
  let boundary = -1;
  for (const match of text.matchAll(/[.!?;:](?:\s|$)/g)) {
    if (match.index >= 35) {
      boundary = match.index;
      break;
    }
  }
  if (boundary >= 0) {
    const chunk = text.slice(0, boundary + 1).trim();
    state.speechBuffer = text.slice(boundary + 1).trimStart();
    return chunk;
  }
  if (text.length >= 320) {
    const splitAt = Math.max(120, text.lastIndexOf(" ", 300));
    const chunk = text.slice(0, splitAt).trim();
    state.speechBuffer = text.slice(splitAt).trimStart();
    // Indicar limite de oração ao sintetizador, sem cortar a palavra.
    return /[.!?;,]$/.test(chunk) ? chunk : `${chunk},`;
  }
  return "";
}

function stopSpeech() {
  window.CelsiusResponseActions?.stopReading?.();
  state.speechGeneration += 1;
  state.speechBuffer = "";
  state.speechReceivedChunks = false;
  state.speechReceivedText = "";
  state.speechAbortController?.abort();
  state.speechAbortController = null;
  state.currentAudioStop?.();
  state.currentAudioStop = null;
  if (state.currentAudio) {
    state.currentAudio.pause();
    state.currentAudio.src = "";
    state.currentAudio = null;
  }
  state.speechSynthesisChain = Promise.resolve();
  state.speechPlaybackChain = Promise.resolve();
  state.speechPendingPlayback = 0;
  state.speechQueued = 0;
  stopJarvisOutputMeter();
  setJarvisMode(state.voiceInputRecording ? "listening" : state.busy ? "thinking" : "idle");
  syncJarvisControls();
}

function smoothSpeechBoundary(text, continuation) {
  // Manter o ponto final real: trocar por vírgula induzia o TTS a
  // continuar a frase e fazia algumas terminações soarem incompletas.
  return text.trim();
}

async function playSpeechBlob(blob, generation) {
  if (!state.voiceEnabled || generation !== state.speechGeneration) return;
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  state.currentAudio = audio;
  setJarvisMode("speaking");
  startJarvisOutputMeter(audio);
  try {
    await new Promise((resolve, reject) => {
      let settled = false;
      const finish = (error = null) => {
        if (settled) return;
        settled = true;
        state.currentAudioStop = null;
        if (error) reject(error);
        else resolve();
      };
      state.currentAudioStop = () => finish();
      audio.addEventListener("ended", () => finish(), { once: true });
      audio.addEventListener(
        "error",
        () => finish(new Error("Falha ao reproduzir o audio.")),
        { once: true },
      );
      audio.play().catch(finish);
    });
  } finally {
    URL.revokeObjectURL(url);
    if (state.currentAudio === audio) { state.currentAudio = null; stopJarvisOutputMeter(); }
    if (generation === state.speechGeneration) {
      state.speechPendingPlayback = Math.max(0, state.speechPendingPlayback - 1);
      if (!state.speechPendingPlayback) {
        if (state.voiceInputBargeIn) cancelVoiceInput();
        setJarvisMode(state.busy ? "thinking" : "idle");
      }
    }
  }
}

function queueSpeech(text, continuation = true) {
  if (state.jarvisSuppressSpeechUntilNextTurn) return;
  const clean = smoothSpeechBoundary(text, continuation);
  if (!state.voiceEnabled || !clean) return;
  const generation = state.speechGeneration;
  state.speechQueued += 1;
  syncJarvisConversation();
  state.speechSynthesisChain = state.speechSynthesisChain.then(async () => {
    if (!state.voiceEnabled || generation !== state.speechGeneration) return;
    const controller = new AbortController();
    state.speechAbortController = controller;
    let blob;
    try {
      blob = await apiBinary("/voice/synthesize", {
        method: "POST",
        json: { text: clean },
        signal: controller.signal,
      });
    } finally {
      if (state.speechAbortController === controller) state.speechAbortController = null;
    }
    if (!state.voiceEnabled || generation !== state.speechGeneration) return;
    state.speechPendingPlayback += 1;
    state.speechPlaybackChain = state.speechPlaybackChain
      .then(() => playSpeechBlob(blob, generation))
      .catch((error) => {
        if (error.name !== "AbortError") showToast(`Voz: ${error.message}`, "error");
      });
  }).catch((error) => {
    if (error.name !== "AbortError") showToast(`Voz: ${error.message}`, "error");
  }).finally(() => {
    if (generation === state.speechGeneration) state.speechQueued = Math.max(0, state.speechQueued - 1);
    syncJarvisConversation();
  });
}

function consumeSpeechText(text, force = false) {
  if (state.jarvisSuppressSpeechUntilNextTurn) return;
  if (!state.voiceEnabled) return;
  if (text) state.speechBuffer += text;
  let chunk = nextSpeechChunk(force);
  while (chunk) {
    queueSpeech(chunk, !force);
    chunk = nextSpeechChunk(force);
  }
}

function setVoiceEnabled(enabled, notify = true) {
  state.voiceEnabled = Boolean(enabled);
  elements.voiceToggle.checked = state.voiceEnabled;
  localStorage.setItem("celsius-voice-enabled", String(state.voiceEnabled));
  syncJarvisControls();
  if (!state.voiceEnabled) {
    stopSpeech();
  } else if (notify && state.voiceRequiresInternet) {
    showToast("A voz Edge TTS usa internet; o texto e o modelo continuam locais.");
  }
}

async function loadVoiceCapabilities() {
  try {
    const data = await api("/voice");
    state.voiceRequiresInternet = Boolean(data.requires_internet);
    const savedVoice = localStorage.getItem("celsius-voice-enabled") === "true";
    setVoiceEnabled(savedVoice, false);
    syncJarvisControls();
  } catch (error) {
    elements.voiceToggle.disabled = true;
    showToast(`Voz: ${error.message}`, "error");
  }
}

function autoResizeInput() {
  elements.input.style.height = "auto";
  elements.input.style.height = `${Math.min(elements.input.scrollHeight, 180)}px`;
  updateSendState();
}

function updateSendState() {
  const hasContent = Boolean(elements.input.value.trim() || state.files.length);
  elements.sendButton.disabled = state.busy ? false : !hasContent;
  elements.sendButton.classList.toggle("busy", state.busy);
  elements.sendButton.setAttribute(
    "aria-label",
    state.busy ? "Interromper resposta" : "Enviar mensagem",
  );
  elements.attachButton.disabled = state.busy;
  elements.voiceInputButton.disabled = state.busy || state.voiceInputBusy || state.voiceInputRequestPending;
  setJarvisMode(state.voiceInputRecording ? "listening" : state.currentAudio ? "speaking"
    : (state.busy || state.voiceInputBusy) ? "thinking" : "idle");
}

function isNearBottom() {
  const distance = elements.messages.scrollHeight - elements.messages.scrollTop - elements.messages.clientHeight;
  return distance < 120;
}

function scrollToLatest(force = false) {
  if (force || isNearBottom()) {
    elements.messages.scrollTop = elements.messages.scrollHeight;
    elements.scrollLatest.hidden = true;
  } else {
    elements.scrollLatest.hidden = false;
  }
}

function appendInline(parent, text) {
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g;
  let position = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > position) {
      parent.append(document.createTextNode(text.slice(position, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      parent.append(strong);
    } else if (token.startsWith("`")) {
      const code = document.createElement("code");
      code.textContent = token.slice(1, -1);
      parent.append(code);
    } else {
      const parts = token.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      const link = document.createElement("a");
      link.textContent = parts[1];
      link.href = parts[2];
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      parent.append(link);
    }
    position = match.index + token.length;
  }
  if (position < text.length) {
    parent.append(document.createTextNode(text.slice(position)));
  }
}

function renderMarkdown(container, text) {
  container.replaceChildren();
  const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    const tableHeader = line.includes("|") ? markdownTableCells(line) : [];
    const tableSeparator = index + 1 < lines.length ? markdownTableCells(lines[index + 1]) : [];
    if (tableHeader.length > 1 && tableSeparator.length === tableHeader.length
        && tableSeparator.every((cell) => /^:?-{3,}:?$/.test(cell))) {
      const wrapper = document.createElement("div");
      wrapper.className = "chat-table-scroll";
      const table = document.createElement("table");
      const head = document.createElement("thead");
      const headerRow = document.createElement("tr");
      for (const value of tableHeader) {
        const cell = document.createElement("th");
        cell.scope = "col";
        appendInline(cell, value);
        headerRow.append(cell);
      }
      head.append(headerRow);
      table.append(head);
      const body = document.createElement("tbody");
      index += 2;
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
        const values = markdownTableCells(lines[index]);
        const row = document.createElement("tr");
        tableHeader.forEach((_header, column) => {
          const cell = document.createElement("td");
          appendInline(cell, values[column] || "");
          row.append(cell);
        });
        body.append(row);
        index += 1;
      }
      table.append(body);
      wrapper.append(table);
      container.append(wrapper);
      continue;
    }
    if (line.startsWith("```")) {
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      const content = [];
      index += 1;
      while (index < lines.length && !lines[index].startsWith("```")) {
        content.push(lines[index]);
        index += 1;
      }
      code.textContent = content.join("\n");
      pre.append(code);
      container.append(pre);
      index += 1;
      continue;
    }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      const title = document.createElement(`h${heading[1].length}`);
      appendInline(title, heading[2]);
      container.append(title);
      index += 1;
      continue;
    }
    if (/^[-*]\s+/.test(line)) {
      const list = document.createElement("ul");
      while (index < lines.length && /^[-*]\s+/.test(lines[index])) {
        const item = document.createElement("li");
        appendInline(item, lines[index].replace(/^[-*]\s+/, ""));
        list.append(item);
        index += 1;
      }
      container.append(list);
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const list = document.createElement("ol");
      list.start = Number(line.match(/^\d+/)[0]);
      while (index < lines.length && /^\d+\.\s+/.test(lines[index])) {
        const item = document.createElement("li");
        appendInline(item, lines[index].replace(/^\d+\.\s+/, ""));
        list.append(item);
        index += 1;
      }
      container.append(list);
      continue;
    }
    if (line.startsWith("> ")) {
      const quote = document.createElement("blockquote");
      appendInline(quote, line.slice(2));
      container.append(quote);
      index += 1;
      continue;
    }

    const paragraph = document.createElement("p");
    const paragraphLines = [line];
    index += 1;
    while (
      index < lines.length
      && lines[index].trim()
      && !/^(#{1,3})\s+/.test(lines[index])
      && !/^[-*]\s+/.test(lines[index])
      && !/^\d+\.\s+/.test(lines[index])
      && !lines[index].startsWith("```")
      && !(lines[index].includes("|") && index + 1 < lines.length
           && markdownTableCells(lines[index + 1]).every((cell) => /^:?-{3,}:?$/.test(cell)))
    ) {
      paragraphLines.push(lines[index]);
      index += 1;
    }
    appendInline(paragraph, paragraphLines.join("\n"));
    container.append(paragraph);
  }
}

function markdownTableCells(line) {
  return line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/)
    .map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

function attachmentName(item) {
  return item.name || item.filename || "Arquivo";
}

async function downloadChatAttachment(item) {
  try {
    const blob = await apiBinary(`/chat/attachments/${encodeURIComponent(item.id)}`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = attachmentName(item);
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    showToast(error.message || "Nao foi possivel baixar o arquivo.", "error");
  }
}

function imageMimeType(item) {
  const match = attachmentName(item).toLowerCase().match(/\.(png|jpe?g|gif|webp)$/);
  if (!match) return "";
  return { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp" }[match[1]];
}

async function renderGeneratedImage(container, attachment, mimeType) {
  const figure = document.createElement("figure");
  figure.className = "message-image";
  const status = document.createElement("figcaption");
  status.textContent = "Carregando imagem…";
  figure.append(status);
  const download = document.createElement("button");
  download.type = "button";
  download.className = "message-image-download";
  download.textContent = "Baixar imagem";
  download.setAttribute("aria-label", `Baixar ${attachmentName(attachment)}`);
  download.addEventListener("click", () => downloadChatAttachment(attachment));
  figure.append(download);
  container.append(figure);
  try {
    const blob = await apiBinary(`/chat/attachments/${encodeURIComponent(attachment.id)}`);
    if (!figure.isConnected) return;
    const url = URL.createObjectURL(new Blob([blob], { type: mimeType }));
    const img = document.createElement("img");
    img.alt = attachmentName(attachment);
    img.onload = () => { URL.revokeObjectURL(url); status.remove(); };
    img.onerror = () => { URL.revokeObjectURL(url); status.textContent = "Não foi possível exibir a imagem."; };
    img.src = url;
    figure.prepend(img);
  } catch (_error) {
    status.textContent = "Não foi possível carregar a imagem.";
  }
}

function isSpreadsheetAttachment(item) {
  return /\.xlsx$/i.test(attachmentName(item));
}

async function renderGeneratedSpreadsheet(container, attachment) {
  // The server returns bounded, authenticated JSON. Never inject workbook
  // values into HTML: cell contents are always assigned using textContent.
  const panel = document.createElement("section");
  panel.className = "message-spreadsheet";
  panel.setAttribute("aria-label", "Prévia da planilha " + attachmentName(attachment));

  const heading = document.createElement("header");
  heading.className = "message-spreadsheet-heading";
  const title = document.createElement("div");
  title.className = "message-spreadsheet-title";
  title.textContent = "Prévia da planilha";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "message-spreadsheet-toggle";
  toggle.textContent = "Recolher";
  toggle.setAttribute("aria-expanded", "true");
  heading.append(title, toggle);

  const content = document.createElement("div");
  content.className = "message-spreadsheet-body";
  const status = document.createElement("p");
  status.className = "message-spreadsheet-status";
  status.setAttribute("role", "status");
  status.textContent = "Abrindo planilha…";
  content.append(status);
  panel.append(heading, content);
  container.append(panel);

  toggle.addEventListener("click", () => {
    content.hidden = !content.hidden;
    toggle.textContent = content.hidden ? "Abrir prévia" : "Recolher";
    toggle.setAttribute("aria-expanded", String(!content.hidden));
  });

  function renderSheet(sheet, tabs, sheetIndex, sheetList) {
    const view = document.createElement("div");
    view.className = "message-spreadsheet-table-scroll";
    view.setAttribute("tabindex", "0");
    view.setAttribute("aria-label", "Tabela da aba " + String(sheet.name || ""));
    const table = document.createElement("table");
    const head = document.createElement("thead");
    const headRow = document.createElement("tr");
    for (const item of (Array.isArray(sheet.headers) ? sheet.headers : []).slice(0, 16)) {
      const cell = document.createElement("th");
      cell.scope = "col";
      cell.textContent = String(item ?? "");
      headRow.append(cell);
    }
    head.append(headRow);
    table.append(head);
    const body = document.createElement("tbody");
    for (const values of (Array.isArray(sheet.rows) ? sheet.rows : []).slice(0, 100)) {
      const row = document.createElement("tr");
      for (const value of (Array.isArray(values) ? values : []).slice(0, 16)) {
        const cell = document.createElement("td");
        cell.textContent = String(value ?? "");
        row.append(cell);
      }
      body.append(row);
    }
    table.append(body);
    view.append(table);

    const footer = document.createElement("p");
    footer.className = "message-spreadsheet-footnote";
    const displayed = Math.min(100, Array.isArray(sheet.rows) ? sheet.rows.length : 0);
    const total = Number(sheet.row_count) || 0;
    footer.textContent = sheet.truncated
      ? `Exibindo ${displayed} de ${total} linhas. Baixe o Excel para visualizar tudo.`
      : `${total} linha(s) na aba. O arquivo completo continua disponível para download.`;
    sheetList.replaceChildren(view, footer);
    for (const [index, tab] of [...tabs.children].entries()) {
      tab.setAttribute("aria-selected", String(index === sheetIndex));
      tab.classList.toggle("active", index === sheetIndex);
    }
  }

  try {
    const response = await api(
      `/chat/attachments/${encodeURIComponent(attachment.id)}/preview`
    );
    if (!panel.isConnected) return;
    const sheets = Array.isArray(response.sheets) ? response.sheets.slice(0, 4) : [];
    if (!sheets.length) {
      status.textContent = "A planilha não contém abas visíveis para prévia.";
      return;
    }
    const tabs = document.createElement("div");
    tabs.className = "message-spreadsheet-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Abas da planilha");
    const sheetList = document.createElement("div");
    sheetList.className = "message-spreadsheet-content";
    sheets.forEach((sheet, index) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.textContent = String(sheet.name || `Aba ${index + 1}`);
      tab.addEventListener("click", () => renderSheet(sheet, tabs, index, sheetList));
      tabs.append(tab);
    });
    content.replaceChildren(tabs, sheetList);
    renderSheet(sheets[0], tabs, 0, sheetList);
  } catch (error) {
    status.textContent = "Não foi possível abrir a prévia. O arquivo permanece disponível para download.";
  }
}

function renderMessageAttachments(container, attachments = [], downloadable = false) {
  if (!attachments.length) return;
  const list = document.createElement("div");
  list.className = "message-attachments";
  for (const attachment of attachments) {
    // Only files the assistant produced survive the turn; the user's own uploads
    // are deleted once the answer is stored, so those stay as plain labels.
    const canDownload = downloadable && Boolean(attachment.id);
    const mimeType = canDownload && imageMimeType(attachment);
    if (mimeType) {
      renderGeneratedImage(list, attachment, mimeType);
      continue;
    }
    const item = document.createElement(canDownload ? "a" : "span");
    item.className = "message-file";
    if (canDownload) {
      item.href = "#";
      item.title = "Baixar arquivo";
      item.addEventListener("click", (event) => {
        event.preventDefault();
        downloadChatAttachment(attachment);
      });
    }
    item.innerHTML = svg.file;
    const name = document.createElement("span");
    name.textContent = attachmentName(attachment);
    item.append(name);
    if (canDownload && Number(attachment.size) > 0) {
      const size = document.createElement("small");
      size.className = "message-file-size";
      size.textContent = formatFileSize(attachment.size);
      item.append(size);
    }
    list.append(item);
    if (canDownload && isSpreadsheetAttachment(attachment)) {
      renderGeneratedSpreadsheet(list, attachment);
    }
  }
  container.append(list);
}

function createMessage(role, content = "", attachments = [], options = {}) {
  elements.emptyState.hidden = true;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "assistant" ? "C" : "V";
  const column = document.createElement("div");
  column.className = "message-column";
  const name = document.createElement("div");
  name.className = "message-name";
  name.textContent = role === "assistant" ? "Celsius" : "Voce";
  const status = document.createElement("div");
  status.className = "message-status";
  const body = document.createElement("div");
  body.className = "message-content";
  renderMarkdown(body, content);
  column.prepend(name, status, body);
  article.append(avatar, column);
  elements.messages.append(article);
  // Only the assistant's files are still on disk at this point, so only its
  // attachments are offered for download.
  const view = { article, column, status, body, role };
  view.workspace = chatWorkspace();
  view.setAttachments = (items = []) => appendMessageAttachments(view, items);
  if (attachments && attachments.length) view.setAttachments(attachments);
  window.CelsiusResponseActions?.attach(view, content, options);
  scrollToLatest(true);
  return view;
}

function appendMessageAttachments(view, attachments = []) {
  if (!view?.column || !attachments?.length) return;
  view.column.querySelector(".message-attachments")?.remove();
  renderMessageAttachments(view.column, attachments, view.role === "assistant");
  // Barra sempre após os anexos, inclusive quando chegam só ao fim do streaming.
  if (view.actions) view.column.append(view.actions);
}

function submitWorkCommand(command) {
  if (!command || state.busy) return false;
  elements.input.value = command;
  autoResizeInput();
  sendMessage();
  return true;
}

function renderWorkApproval(container, text) {
  if (!state.workMode || !container || container.querySelector(".work-approval")) return;
  const match = String(text || "").match(/AUTORIZAR\s+([A-Z0-9]{6,12})/i);
  if (!match) return;
  const code = match[1].toUpperCase();
  const card = document.createElement("section");
  card.className = "work-approval";
  card.dataset.code = code;
  card.dataset.inventory = /estoque|produt[oa]/i.test(text) ? "true" : "false";
  card.dataset.direction = /sa[ií]da|baixa/i.test(text) ? "saida" : /entrada/i.test(text) ? "entrada" : "";
  card.setAttribute("aria-label", "Confirmacao necessaria");
  const icon = document.createElement("span");
  icon.className = "work-approval-icon";
  icon.textContent = "!";
  const copy = document.createElement("div");
  copy.className = "work-approval-copy";
  copy.innerHTML = "<strong>Sua confirmacao e necessaria</strong><span>Revise a acao descrita acima antes de continuar.</span>";
  const actions = document.createElement("div");
  actions.className = "work-approval-actions";
  const reject = document.createElement("button");
  reject.type = "button";
  reject.className = "work-secondary-button";
  reject.textContent = "Recusar";
  reject.addEventListener("click", () => { if (submitWorkCommand(`CANCELAR ${code}`)) { card.dataset.resolved = "true"; elements.workApprovalNotice.hidden = true; elements.workActivity.classList.remove("approval-pending"); } });
  const approve = document.createElement("button");
  approve.type = "button";
  approve.className = "work-primary-button";
  approve.textContent = "Autorizar e continuar";
  approve.addEventListener("click", () => { if (submitWorkCommand(`AUTORIZAR ${code}`)) { card.dataset.resolved = "true"; elements.workApprovalNotice.hidden = true; elements.workActivity.classList.remove("approval-pending"); } });
  actions.append(reject, approve);
  card.append(icon, copy, actions);
  container.append(card);
  elements.workApprovalNotice.hidden = false;
  elements.workActivity.classList.add("approval-pending");
  void loadLatestWorkTask();
}

function setStreamStatus(text) {
  if (!state.streamMessage) {
    state.streamMessage = createMessage("assistant");
  }
  state.streamMessage.status.textContent = text || "";
  state.streamMessage.status.classList.toggle("active", Boolean(text));
  if (text) addWorkActivity(text);
  if (text && state.jarvisEnabled && state.jarvisMode !== "speaking") {
    setJarvisMode("thinking");
  }
}

function appendStream(text) {
  if (!state.streamMessage) {
    state.streamMessage = createMessage("assistant");
  }
  state.streamingText += text;
  state.speechReceivedChunks = true;
  state.speechReceivedText += text;
  consumeSpeechText(text);
  renderMarkdown(state.streamMessage.body, state.streamingText);
  state.streamMessage.body.classList.add("stream-caret");
  scrollToLatest();
}

function finishStream(text, status = "completed", attachments = [], messageId = "") {
  if (!state.streamMessage) {
    state.streamMessage = createMessage("assistant");
  }
  state.streamingText = text || state.streamingText;
  if (status === "completed" && state.voiceEnabled) {
    const received = state.speechReceivedText;
    const finalText = state.streamingText;
    if (!state.speechReceivedChunks) {
      consumeSpeechText(finalText);
    } else if (finalText.startsWith(received)) {
      // Recupera o sufixo eventualmente perdido durante o streaming.
      consumeSpeechText(finalText.slice(received.length));
    } else if (!received.startsWith(finalText)) {
      // Houve divergência, mas nunca descartar silenciosamente o final da resposta.
      let common = 0;
      while (common < received.length && common < finalText.length && received[common] === finalText[common]) common++;
      if (finalText.length > received.length && common > 0) consumeSpeechText(finalText.slice(received.length));
      showToast("O fluxo de áudio divergiu da resposta final. Use Ler em voz alta para ouvir o texto completo.", "error");
    }
    consumeSpeechText("", true);
  } else if (status !== "completed") {
    stopSpeech();
  }
  renderMarkdown(state.streamMessage.body, state.streamingText);
  window.CelsiusResponseActions?.attach(state.streamMessage, state.streamingText, {
    conversationId: state.conversationId, messageId, workspace: chatWorkspace(),
  });
  renderWorkApproval(state.streamMessage.column || state.streamMessage.body.parentElement, state.streamingText);
  if (attachments && attachments.length) {
    state.streamMessage.setAttachments?.(attachments);
  }
  if (state.streamMessage.actions) state.streamMessage.column.append(state.streamMessage.actions);
  state.streamMessage.body.classList.remove("stream-caret");
  state.streamMessage.status.textContent = "";
  state.streamMessage.status.classList.remove("active");
  if (status === "cancelled" && !state.streamingText) {
    renderMarkdown(state.streamMessage.body, "Resposta interrompida.");
  }
  state.busy = false;
  state.sendPending = false;
  state.activeJobId = "";
  window.clearInterval(state.pollTimer);
  state.pollTimer = null;
  finishWorkActivity(status);
  updateSendState();
  scrollToLatest(true);
  loadConversations();
}

function parkActiveChat() {
  if (!state.busy) return true;
  if (state.sendPending || !state.activeJobId || !state.conversationId) {
    showToast("Aguarde o servidor receber esta mensagem antes de mudar de conversa.");
    return false;
  }
  const conversationId = state.conversationId;
  const jobId = state.activeJobId;
  const ownerId = state.currentUser?.id;
  window.clearInterval(state.pollTimer);
  state.pollTimer = null;
  const previous = state.backgroundJobs.get(conversationId);
  if (previous) window.clearInterval(previous.timer);
  const background = { id: jobId, ownerId, timer: null };
  state.backgroundJobs.set(conversationId, background);
  background.timer = window.setInterval(async () => {
    if (state.backgroundJobs.get(conversationId) !== background ||
        state.currentUser?.id !== ownerId) return;
    try {
      const data = await api(`/chat/jobs/${jobId}`);
      if (state.backgroundJobs.get(conversationId) !== background ||
          state.currentUser?.id !== ownerId) return;
      if (["completed", "failed", "cancelled"].includes(data.job?.status)) {
        window.clearInterval(background.timer);
        state.backgroundJobs.delete(conversationId);
        loadConversations();
      }
    } catch (_error) {
      // Preserve server-side work across temporary disconnects.
    }
  }, 2500);
  state.busy = false;
  state.sendPending = false;
  state.activeJobId = "";
  state.streamMessage = null;
  state.streamingText = "";
  stopSpeech();
  updateSendState();
  return true;
}

function clearBackgroundChats() {
  for (const job of state.backgroundJobs.values()) window.clearInterval(job.timer);
  state.backgroundJobs.clear();
  window.clearInterval(state.pollTimer);
  state.pollTimer = null;
  state.busy = false;
  state.sendPending = false;
  state.activeJobId = "";
  state.streamMessage = null;
  state.streamingText = "";
}

function resumeBackgroundChat(conversationId) {
  const background = state.backgroundJobs.get(conversationId);
  if (!background) return;
  window.clearInterval(background.timer);
  state.backgroundJobs.delete(conversationId);
  state.busy = true;
  state.activeJobId = background.id;
  state.streamMessage = createMessage("assistant");
  setStreamStatus("Tarefa em andamento — acompanhando resultado");
  startPolling(background.id);
  updateSendState();
}

function resetConversation() {
  if (!parkActiveChat()) return;
  state.chatNavigationSequence += 1;
  stopSpeech();
  state.conversationId = "";
  state.streamingText = "";
  state.streamMessage = null;
  state.workActivity = [];
  state.workAgents = [];
  state.workTaskId = "";
  state.workTask = null;
  elements.workDetailsButton.hidden = true;
  elements.workDetails.hidden = true;
  elements.workActivity.hidden = true;
  elements.workApprovalNotice.hidden = true;
  elements.workActivity.classList.remove("approval-pending");
  updateWorkIndicator();
  elements.messages.replaceChildren(elements.emptyState);
  elements.emptyState.hidden = false;
  window.CelsiusHomeGreeting?.next();
  state.chatTitle = "Nova conversa";
  elements.conversationTitle.textContent = state.chatTitle;
  document.querySelectorAll(".conversation-item.active").forEach((item) => item.classList.remove("active"));
  document.querySelectorAll(".conversation-row.active").forEach((item) => item.classList.remove("active"));
  showView("chat");
  elements.input.focus();
}

function renderConversationList(items) {
  elements.conversationList.replaceChildren();
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "conversation-placeholder";
    empty.textContent = "Nenhuma conversa ainda.";
    elements.conversationList.append(empty);
    return;
  }
  for (const conversation of items) {
    const row = document.createElement("div");
    row.className = "conversation-row";
    row.classList.toggle("active", conversation.id === state.conversationId);
    const button = document.createElement("button");
    button.className = "conversation-item";
    button.classList.toggle("active", conversation.id === state.conversationId);
    button.type = "button";
    button.dataset.id = conversation.id;
    button.innerHTML = svg.message;
    const title = document.createElement("span");
    title.textContent = conversation.title || "Nova conversa";
    button.append(title);
    button.addEventListener("click", () => loadConversation(conversation.id));
    const remove = document.createElement("button");
    remove.className = "conversation-delete";
    remove.type = "button";
    remove.title = "Excluir conversa";
    remove.setAttribute("aria-label", `Excluir conversa ${title.textContent}`);
    remove.innerHTML = svg.trash;
    remove.addEventListener("click", () => deleteConversation(conversation));
    row.append(button, remove);
    elements.conversationList.append(row);
  }
}

async function deleteConversation(conversation) {
  if ((state.busy && state.conversationId === conversation.id) || state.backgroundJobs.has(conversation.id)) {
    showToast("Interrompa a resposta atual antes de excluir esta conversa.", "error");
    return;
  }
  if (!window.confirm(`Excluir "${conversation.title || "Nova conversa"}" apenas do espaço ${chatWorkspace() === "education" ? "Educação" : "Empresarial"}? O conteúdo do outro espaço será mantido.`)) return;
  try {
    await api(`/chat/conversations/${encodeURIComponent(conversation.id)}?workspace=${encodeURIComponent(chatWorkspace())}`, {
      method: "DELETE",
    });
    if (state.conversationId === conversation.id) resetConversation();
    await loadConversations();
    showToast("Conversa excluída deste espaço.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function loadConversations() {
  const workspace = chatWorkspace();
  const sequence = ++state.conversationListRequestSequence;
  try {
    const data = await api(`/chat/conversations?workspace=${encodeURIComponent(workspace)}`);
    if (sequence !== state.conversationListRequestSequence || workspace !== chatWorkspace()) return;
    renderConversationList(data.items || []);
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function loadConversation(conversationId) {
  if (!parkActiveChat()) return;
  const sequence = ++state.chatNavigationSequence;
  const workspace = chatWorkspace();
  try {
    const data = await api(`/chat/conversations/${encodeURIComponent(conversationId)}?workspace=${encodeURIComponent(workspace)}`);
    if (sequence !== state.chatNavigationSequence || workspace !== chatWorkspace()) return;
    const conversation = data.conversation;
    stopSpeech();
    state.conversationId = conversation.id;
    state.streamMessage = null;
    state.streamingText = "";
    state.workTask = null;
    state.workTaskId = "";
    state.workActivity = [];
    elements.workActivity.hidden = true;
    elements.workApprovalNotice.hidden = true;
    elements.workActivity.classList.remove("approval-pending");
    elements.messages.replaceChildren();
    for (const message of conversation.messages || []) {
      createMessage(
        message.role === "assistant" ? "assistant" : "user",
        message.content || "",
        message.metadata?.attachments || [],
        {messageId: message.id, conversationId: conversation.id, rating: message.metadata?.user_rating || null},
      );
    }
    if (!(conversation.messages || []).length) {
      elements.messages.append(elements.emptyState);
      elements.emptyState.hidden = false;
    }
    state.chatTitle = conversation.title || "Nova conversa";
    elements.conversationTitle.textContent = state.chatTitle;
    document.querySelectorAll(".conversation-item").forEach((item) => {
      item.classList.toggle("active", item.dataset.id === conversation.id);
    });
    document.querySelectorAll(".conversation-row").forEach((item) => {
      item.classList.toggle("active", item.querySelector(".conversation-item")?.dataset.id === conversation.id);
    });
    scrollToLatest(true);
    showView("chat");
    resumeBackgroundChat(conversation.id);
  } catch (error) {
    showToast(error.message, "error");
  }
}

function renderSelectedFiles() {
  elements.attachmentList.replaceChildren();
  state.files.forEach((file, index) => {
    const chip = document.createElement("div");
    chip.className = "attachment-chip";
    chip.innerHTML = svg.file;
    const name = document.createElement("span");
    name.textContent = file.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remover ${file.name}`);
    remove.innerHTML = svg.close;
    remove.addEventListener("click", () => {
      state.files.splice(index, 1);
      renderSelectedFiles();
      updateSendState();
    });
    chip.append(name, remove);
    elements.attachmentList.append(chip);
  });
}

function selectFiles(fileList) {
  for (const file of Array.from(fileList)) {
    if (state.files.length >= 10) {
      showToast("Limite de 10 anexos por mensagem.", "error");
      break;
    }
    const duplicate = state.files.some((current) => current.name === file.name && current.size === file.size);
    if (!duplicate) state.files.push(file);
  }
  elements.fileInput.value = "";
  renderSelectedFiles();
  updateSendState();
}

async function uploadFiles(files) {
  const attachmentIds = [];
  for (let index = 0; index < files.length; index += 1) {
    const file = files[index];
    setStreamStatus(`Enviando anexo ${index + 1} de ${files.length}`);
    const data = await api("/chat/attachments", {
      method: "POST",
      headers: { "X-Celsius-Filename": encodeURIComponent(file.name) },
      body: file,
    });
    attachmentIds.push(data.attachment.id);
  }
  return attachmentIds;
}

function startPolling(jobId) {
  window.clearInterval(state.pollTimer);
  state.pollTimer = window.setInterval(async () => {
    if (state.activeJobId !== jobId) return;
    try {
      const data = await api(`/chat/jobs/${jobId}`);
      if (state.activeJobId !== jobId) return;
      const job = data.job;
      if (job.status === "completed") finishStream(job.response, "completed", job.attachments);
      if (job.status === "failed") {
        finishStream(`Erro: ${job.error}`, "failed");
      }
      if (job.status === "cancelled") {
        finishStream(job.response || "", "cancelled", job.attachments);
      }
    } catch (_error) {
      // WebSocket reconnect and the next poll will recover transient failures.
    }
  }, 800);
}

function setVoiceInputStatus(text = "") {
  elements.voiceInputStatus.textContent = text;
  elements.voiceInputStatus.hidden = !text;
  elements.composerDefaultNote.hidden = Boolean(text);
}

function voiceInputRms(samples) {
  let sum = 0;
  for (let index = 0; index < samples.length; index += 1) sum += samples[index] ** 2;
  return Math.sqrt(sum / Math.max(1, samples.length));
}

function flattenVoiceInput(chunks) {
  const length = chunks.reduce((total, chunk) => total + chunk.length, 0);
  const samples = new Float32Array(length);
  let offset = 0;
  chunks.forEach((chunk) => {
    samples.set(chunk, offset);
    offset += chunk.length;
  });
  return samples;
}

function downsampleVoiceInput(samples, sourceRate, targetRate = 16000) {
  if (sourceRate === targetRate) return samples;
  const ratio = sourceRate / targetRate;
  const result = new Float32Array(Math.max(1, Math.round(samples.length / ratio)));
  for (let index = 0; index < result.length; index += 1) {
    const start = Math.floor(index * ratio);
    const end = Math.min(Math.floor((index + 1) * ratio), samples.length);
    let sum = 0;
    for (let cursor = start; cursor < end; cursor += 1) sum += samples[cursor];
    result[index] = sum / Math.max(1, end - start);
  }
  return result;
}

function writeVoiceInputAscii(view, offset, text) {
  for (let index = 0; index < text.length; index += 1) {
    view.setUint8(offset + index, text.charCodeAt(index));
  }
}

function encodeVoiceInputWav(chunks, sourceRate) {
  const samples = downsampleVoiceInput(flattenVoiceInput(chunks), sourceRate);
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  writeVoiceInputAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeVoiceInputAscii(view, 8, "WAVE");
  writeVoiceInputAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true);
  view.setUint32(28, 32000, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeVoiceInputAscii(view, 36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  samples.forEach((sampleValue) => {
    const sample = Math.max(-1, Math.min(1, sampleValue));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    offset += 2;
  });
  return new Blob([view], { type: "audio/wav" });
}

async function voiceInputBase64(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 32768) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 32768));
  }
  return btoa(binary);
}

function cleanupVoiceInputCapture() {
  window.clearTimeout(state.voiceInputTimer);
  if (state.voiceInputProcessor) state.voiceInputProcessor.disconnect();
  if (state.voiceInputSource) state.voiceInputSource.disconnect();
  if (state.voiceInputStream) state.voiceInputStream.getTracks().forEach((track) => track.stop());
  if (state.voiceInputContext) state.voiceInputContext.close().catch(() => {});
  state.voiceInputStream = null;
  state.voiceInputContext = null;
  state.voiceInputSource = null;
  state.voiceInputProcessor = null;
  state.voiceInputRecording = false;
  state.voiceInputTurn = null;
  state.voiceInputBargeIn = false;
  state.voiceInputBargeDetector = null;
  state.voiceInputInterrupted = false;
  state.voiceInputChunks = [];
  state.jarvisAudioLevel = 0;
  elements.voiceInputButton.classList.remove("recording");
  elements.voiceInputButton.setAttribute("aria-label", "Fazer pergunta por audio");
  elements.voiceInputButton.title = "Fazer pergunta por audio";
}

function cancelVoiceInput() {
  state.voiceInputGeneration += 1;
  state.voiceInputController?.abort();
  state.voiceInputController = null;
  cleanupVoiceInputCapture();
  state.voiceInputBusy = false;
  state.voiceInputRequestPending = false;
  state.jarvisMicrophoneOwned = false;
  setVoiceInputStatus("");
  updateSendState();
}

function spokenInventoryDecision(transcript) {
  const phrase = String(transcript || "").normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[.!?]/g, "").trim().replace(/\s+/g, " ");
  const matched = phrase.match(/^(autorizo|confirmo|recuso|cancelo) (?:a |o )?(entrada|saida|baixa) (?:do |de )?estoque$/);
  if (!matched) return null;
  const direction = matched[2] === "baixa" ? "saida" : matched[2];
  const pending = Array.from(elements.messages.querySelectorAll(".work-approval"))
    .filter((card) => card.dataset.resolved !== "true" && card.dataset.inventory === "true");
  const code = pending.length === 1 ? pending[0].dataset.code : "";
  const matchingStep = (state.workTask?.steps || []).find((step) =>
    step.approval_code === code &&
    step.tool === (direction === "saida" ? "saida_estoque" : "entrada_estoque") &&
    ["awaiting_approval", "waiting_confirmation"].includes(step.status));
  if (state.busy || !state.workMode || pending.length !== 1 ||
      pending[0].dataset.direction !== direction ||
      !/^[A-Z0-9]{6,12}$/.test(code || "") || !matchingStep) {
    showToast("Nao ha confirmacao pendente para essa movimentacao.", "error");
    return false;
  }
  pending[0].dataset.resolved = "true";
  return (matched[1] === "recuso" || matched[1] === "cancelo" ? "CANCELAR " : "AUTORIZAR ") +
    pending[0].dataset.code;
}

async function stopVoiceInput({ send = true } = {}) {
  if (!state.voiceInputRecording || state.voiceInputBusy) return;
  const interruptedTurn = state.voiceInputInterrupted;
  const turn = state.voiceInputTurn?.finish();
  if (turn) {
    state.voiceInputChunks = turn.chunks;
    state.voiceInputSpeechDetected = turn.speech;
    if (turn.limit) pauseJarvisConversation();
  }
  state.voiceInputBusy = true;
  const generation = state.voiceInputGeneration;
  const controller = new AbortController();
  state.voiceInputController = controller;
  const chunks = [...state.voiceInputChunks];
  const sampleRate = state.voiceInputContext?.sampleRate || 44100;
  cleanupVoiceInputCapture();
  updateSendState();
  if (!send || !chunks.length || !state.voiceInputSpeechDetected) {
    setVoiceInputStatus("Nenhuma fala detectada. Toque no microfone para tentar novamente.");
    state.voiceInputBusy = false;
    state.voiceInputController = null;
    state.jarvisMicrophoneOwned = false;
    updateSendState();
    return;
  }

  try {
    setVoiceInputStatus("Transcrevendo localmente no computador...");
    const wav = encodeVoiceInputWav(chunks, sampleRate);
    const data = await api("/voice/transcribe", {
      method: "POST",
      signal: controller.signal,
      json: {
        audio_base64: await voiceInputBase64(wav),
        mime_type: "audio/wav",
      },
    });
    if (generation !== state.voiceInputGeneration) return;
    const decision = spokenInventoryDecision(data.transcript);
    if (decision === false) {
      state.voiceInputBusy = false;
      setVoiceInputStatus("Confira a operacao de estoque pendente na tela.");
      updateSendState();
      return;
    }
    if (turn && elements.input.value.trim()) {
      pauseJarvisConversation();
      elements.input.value += data.transcript ? `\n${data.transcript}` : "";
      autoResizeInput();
      setVoiceInputStatus("Sua fala foi acrescentada ao rascunho. Revise e envie quando desejar.");
      return;
    }
    elements.input.value = decision || data.transcript || "";
    autoResizeInput();
    setVoiceInputStatus(`Entendido: ${data.transcript}`);
    state.voiceInputBusy = false;
    updateSendState();
    if (elements.input.value.trim()) {
      if (interruptedTurn && state.busy) {
        // Esperar o cancelamento do turno anterior antes de enviar o novo.
        for (let retry = 0; retry < 50 && state.busy; retry++) {
          await new Promise(resolve => window.setTimeout(resolve, 150));
        }
        if (state.busy) {
          pauseJarvisConversation();
          setVoiceInputStatus("Pergunta preservada no campo. Aguarde o cancelamento e envie.");
          return;
        }
      }
      await sendMessage();
      setVoiceInputStatus(turn?.limit ? "Enviei até o limite de 60 segundos. Retome o microfone para continuar sua pergunta." : "Pergunta enviada por audio.");
      window.setTimeout(() => {
        if (!state.voiceInputRecording) setVoiceInputStatus("");
      }, 1800);
    }
  } catch (error) {
    if (generation !== state.voiceInputGeneration || error.name === "AbortError") return;
    if (state.jarvisConversation) pauseJarvisConversation();
    state.voiceInputBusy = false;
    setVoiceInputStatus(error.message);
    showToast(`Microfone: ${error.message}`, "error");
    updateSendState();
  } finally {
    if (generation === state.voiceInputGeneration) {
      state.voiceInputController = null;
      state.jarvisMicrophoneOwned = false;
      updateSendState();
    }
  }
}

async function startVoiceInput({ jarvis = false, continuous = false, bargeIn = false } = {}) {
  stopJarvisAmbientSound();
  if (state.voiceInputBusy || state.voiceInputRequestPending || (state.busy && !bargeIn)) return;
  if (bargeIn && (!state.jarvisEnabled || !state.jarvisConversation || document.hidden ||
      state.jarvisMode !== "speaking")) return;
  if (state.voiceInputRecording) {
    await stopVoiceInput();
    return;
  }
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!navigator.mediaDevices?.getUserMedia || !AudioContextClass) {
    if (continuous) pauseJarvisConversation();
    showToast("Este navegador nao disponibilizou o microfone.", "error");
    return;
  }
  const generation = ++state.voiceInputGeneration;
  state.jarvisMicrophoneOwned = jarvis;
  state.voiceInputRequestPending = true;
  updateSendState();
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
      },
    });
    if (generation !== state.voiceInputGeneration || (bargeIn &&
        (!state.jarvisEnabled || !state.jarvisConversation || document.hidden ||
        state.jarvisMode !== "speaking"))) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    state.voiceInputStream = stream;
    stream.getTracks().forEach(track => track.addEventListener?.("ended", () => {
      if (generation !== state.voiceInputGeneration) return;
      if (continuous) pauseJarvisConversation();
      cancelVoiceInput();
      setVoiceInputStatus("O microfone foi desconectado. Reconecte e toque no microfone para retomar.");
    }, {once:true}));
    state.voiceInputContext = new AudioContextClass();
    if (state.voiceInputContext.state === "suspended") await state.voiceInputContext.resume();
    if (generation !== state.voiceInputGeneration) return;
    if (state.voiceInputContext.state !== "running") {
      throw new Error("Toque novamente e permita o uso do microfone.");
    }
    state.voiceInputSource = state.voiceInputContext.createMediaStreamSource(state.voiceInputStream);
    state.voiceInputProcessor = state.voiceInputContext.createScriptProcessor(4096, 1, 1);
    state.voiceInputChunks = [];
    state.voiceInputBargeIn = bargeIn;
    state.voiceInputBargeDetector = bargeIn
      ? window.CelsiusVoiceTurn.createBargeIn(state.voiceInputContext.sampleRate) : null;
    state.voiceInputTurn = continuous && !bargeIn
      ? window.CelsiusVoiceTurn.create(state.voiceInputContext.sampleRate) : null;
    state.voiceInputSpeechDetected = false;
    state.voiceInputSilenceStartedAt = 0;
    state.voiceInputProcessor.onaudioprocess = (event) => {
      if (!state.voiceInputRecording) return;
      const samples = new Float32Array(event.inputBuffer.getChannelData(0));
      const level = voiceInputRms(samples);
      state.jarvisAudioLevel = Math.min(1, level * 10);
      if (state.voiceInputBargeIn) {
        // Voz sustentada deve superar o limiar adaptado ao volume de saida.
        if (state.jarvisMode !== "speaking") return;
        const observation = state.voiceInputBargeDetector.push(samples, level, jarvisOutputRms());
        if (!observation.interrupted) return;
        state.voiceInputBargeIn = false;
        state.voiceInputBargeDetector = null;
        state.voiceInputInterrupted = true;
        state.jarvisSuppressSpeechUntilNextTurn = true;
        state.voiceInputTurn = window.CelsiusVoiceTurn.create(state.voiceInputContext.sampleRate);
        for (const frame of observation.chunks) state.voiceInputTurn.push(frame, voiceInputRms(frame));
        state.voiceInputSpeechDetected = true;
        stopSpeech();
        if (state.busy) void cancelResponse();
        setJarvisMode("listening");
        setVoiceInputStatus("Interrompido. Estou ouvindo voce...");
        return;
      }
      if (state.voiceInputTurn) {
        const result = state.voiceInputTurn.push(samples, level);
        state.voiceInputSpeechDetected = result.speech;
        if (result.finished) void stopVoiceInput();
        return;
      }
      state.voiceInputChunks.push(samples);
      if (level > 0.012) {
        state.voiceInputSpeechDetected = true;
        state.voiceInputSilenceStartedAt = 0;
      } else if (state.voiceInputSpeechDetected) {
        if (!state.voiceInputSilenceStartedAt) state.voiceInputSilenceStartedAt = Date.now();
        if (Date.now() - state.voiceInputSilenceStartedAt >= 900) stopVoiceInput();
      }
    };
    state.voiceInputSource.connect(state.voiceInputProcessor);
    state.voiceInputProcessor.connect(state.voiceInputContext.destination);
    state.voiceInputRecording = true;
    if (!bargeIn) setJarvisMode("listening");
    elements.voiceInputButton.classList.add("recording");
    elements.voiceInputButton.setAttribute("aria-label", "Parar e enviar pergunta por audio");
    elements.voiceInputButton.title = "Parar e enviar";
    if (!bargeIn) setVoiceInputStatus("Ouvindo... fale e aguarde, ou toque novamente para enviar.");
    if (!continuous) state.voiceInputTimer = window.setTimeout(() => stopVoiceInput(), 20000);
  } catch (error) {
    if (generation !== state.voiceInputGeneration) return;
    cleanupVoiceInputCapture();
    state.jarvisMicrophoneOwned = false;
    if (continuous) pauseJarvisConversation();
    setJarvisMode("error");
    setVoiceInputStatus("Autorize o microfone deste site HTTPS e tente novamente.");
    showToast(`Microfone: ${error.message}`, "error");
  } finally {
    if (generation === state.voiceInputGeneration) {
      state.voiceInputRequestPending = false;
      syncJarvisControls();
      elements.voiceInputButton.disabled = state.busy || state.voiceInputBusy;
    }
  }
}

async function sendMessage() {
  if (state.busy) {
    await cancelResponse();
    return;
  }
  const typedMessage = elements.input.value.trim();
  if (!typedMessage && !state.files.length) return;
  state.jarvisSuppressSpeechUntilNextTurn = false;
  if (state.jarvisMicrophoneOwned && state.voiceInputBusy) cancelVoiceInput();
  const message = typedMessage || "Analise o arquivo anexado.";
  // The server classifies intent once; Work also supports normal conversation.
  const submittedMessage = message;
  const reasoningEffort = elements.reasoningEffort?.value || "medium";
  // A single HTTP submit has one opaque key even if auth refresh retries it.
  // A new intentional send gets a new key, even when the text is identical.
  const submissionId = window.crypto?.randomUUID?.() || `submit-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}`;
  stopSpeech();
  const selectedFiles = [...state.files];
  let accepted = false;
  createMessage(
    "user",
    message,
    selectedFiles.map((file) => ({ name: file.name, size: file.size })),
  );
  state.busy = true;
  state.sendPending = true;
    state.streamingText = "";
    state.speechBuffer = "";
    state.speechReceivedChunks = false;
    state.speechReceivedText = "";
  state.streamMessage = createMessage("assistant");
  if (state.workMode) resetWorkActivity();
  setStreamStatus(selectedFiles.length ? "Preparando anexos" : "Enviando mensagem");
  elements.input.value = "";
  elements.input.style.height = "auto";
  state.files = [];
  renderSelectedFiles();
  updateSendState();

  // Auto-select agents in Work mode
  if (state.workMode) {
    state.workAgents = [];
    updateWorkIndicator();
    // Show which agents are being activated
    if (state.workAgents.length > 0) {
      const labels = {
        executor: "Executor",
        documentos: "Documentos",
        estoque: "Estoque",
        pesquisador: "Pesquisador",
        desenvolvedor: "Desenvolvedor",
        assistente: "Assistente"
      };
      const agentNames = state.workAgents.map(a => labels[a] || a).join(", ");
      setStreamStatus(`Ativando agentes: ${agentNames}`);
    }
  }

  try {
    const attachmentIds = await uploadFiles(selectedFiles);
    const data = await api("/chat/messages", {
      method: "POST",
      json: {
        message: submittedMessage,
        request_id: submissionId,
        conversation_id: state.conversationId,
        attachment_ids: attachmentIds,
        model_id: state.modelId,
        reasoning_effort: reasoningEffort,
        agent_mode: state.agentMode,
        work_mode: state.workMode,
        work_approval_mode: state.workMode ? state.workApprovalMode : "ask",
        access_modules: state.workMode ? state.workAccessModules : [],
        work_agents: undefined,
      },
    });
    accepted = true;
    state.activeJobId = data.job.id;
    if (state.workMode) {
      state.workAgents = data.job.work_agents?.length ? data.job.work_agents : [data.job.agent_mode];
      updateWorkIndicator();
    }
    state.conversationId = data.job.conversation_id;
    state.sendPending = false;
    startPolling(state.activeJobId);
    loadConversations();
  } catch (error) {
    if (!accepted) {
      elements.input.value = typedMessage;
      state.files = selectedFiles;
      renderSelectedFiles();
    }
    finishStream(`Erro: ${error.message}`, "failed");
    showToast(error.message, "error");
  }
}

async function cancelResponse() {
  stopSpeech();
  if (!state.activeJobId) {
    showToast("A mensagem ainda esta sendo preparada.");
    return;
  }
  try {
    setStreamStatus("Interrompendo resposta");
    await api(`/chat/jobs/${state.activeJobId}/cancel`, { method: "POST" });
  } catch (error) {
    showToast(error.message, "error");
  }
}

function handleChatEvent(event) {
  const payload = event.payload || {};
  if (event.type === "sidebar.updated" && payload.user_id === state.currentUser?.id) {
    if (chatWorkspace() === "business") loadNavigation();
    return;
  }
  const jobId = payload.job_id || "";
  const messageSource = payload.message?.metadata?.source || "";
  if (event.type === "chat.accepted" && ["mobile", "whatsapp"].includes(messageSource) && !state.sendPending) {
    const messageMetadata = payload.message?.metadata || {};
    const messageWorkspace = messageMetadata.agent_mode === "escolar"
      || (messageMetadata.work_agents || []).includes("escolar") ? "education" : "business";
    if (messageWorkspace !== chatWorkspace()) return;
    const origin = messageSource === "whatsapp" ? "WhatsApp" : "celular";
    stopSpeech();
    state.conversationId = payload.conversation_id || "";
    state.activeJobId = jobId;
    state.busy = true;
    state.sendPending = false;
    state.streamingText = "";
    state.speechBuffer = "";
    state.speechReceivedChunks = false;
    state.speechReceivedText = "";
    elements.messages.replaceChildren();
    createMessage("user", payload.message?.content || `Mensagem recebida do ${origin}`);
    state.streamMessage = createMessage("assistant");
    setStreamStatus(`Recebido do ${origin} — preparando resposta`);
    showView("chat");
    updateSendState();
    loadConversations();
    showToast(`Pedido recebido do ${origin}.`);
    return;
  }
  if (event.type === "chat.accepted" && state.sendPending) {
    state.activeJobId = jobId;
    state.conversationId = payload.conversation_id || state.conversationId;
  }
  if (jobId && !state.activeJobId && state.sendPending) {
    state.activeJobId = jobId;
  }
  if (jobId && jobId !== state.activeJobId) return;

  if (event.type === "chat.started") setStreamStatus(state.workMode ? "Planejando a tarefa" : "Pensando");
  if (event.type === "chat.status") setStreamStatus(payload.text || "Pensando");
  if (event.type === "chat.chunk") appendStream(payload.text || "");
  if (event.type === "chat.completed") {
    finishStream(payload.text || "", "completed", payload.attachments, payload.message?.id || "");
  }
  if (event.type === "chat.failed") finishStream(`Erro: ${payload.error || "Falha local"}`, "failed");
  if (event.type === "chat.cancelled") {
    finishStream(payload.text || "", "cancelled", payload.attachments);
  }
  if (event.type === "chat.cancelling") setStreamStatus("Interrompendo resposta");
}

function handleServerEvent(event) {
  if (event.type === "conversation.workspace_deleted") {
    if (event.payload?.workspace === chatWorkspace()) {
      if (event.payload?.conversation_id === state.conversationId) resetConversation();
      loadConversations();
    }
    return;
  }
  if (event.type === "conversation.deleted") {
    if (event.payload?.conversation_id === state.conversationId) resetConversation();
    loadConversations();
    return;
  }
  if (event.type === "inventory.changed") {
    if (chatWorkspace() === "business") loadInventory();
    return;
  }
  if (event.type === "catalog.changed") {
    if (chatWorkspace() === "business") loadProducts();
    return;
  }
  if (event.type === "quotes.changed") {
    if (chatWorkspace() === "business" && state.activeView === "quotes") loadQuotes();
    return;
  }
  if (event.type === "reports.changed") {
    if (chatWorkspace() === "business" && state.activeView === "reports") loadReports();
    return;
  }
  if (event.type === "cases.changed") {
    if (chatWorkspace() === "business" && state.activeView === "cases_deadlines") loadCases();
    return;
  }
  if (event.type === "relationships.changed") {
    if (chatWorkspace() === "business" && event.payload?.kind === state.relationshipKind) loadRelationships();
    return;
  }
  if (event.type === "documents.job") {
    if (chatWorkspace() !== "business") return;
    const job = event.payload?.job;
    const item = state.documentItems.find((document) => document.id === job?.document_id);
    if (!job || !item) {
      loadDocuments();
      return;
    }
    if (item.processing_unconfirmed) {
      loadDocuments();
      return;
    }
    if (newestDocumentJob(item.processing, job) !== job) return;
    item.processing = job;
    renderDocuments();
    return;
  }
  if (event.type === "documents.changed") {
    if (chatWorkspace() === "business") loadDocuments();
    return;
  }
  if (event.type === "agenda.reminder" && event.payload?.event) {
    if (chatWorkspace() === "business") showAgendaReminders([event.payload.event]);
    return;
  }
  if (event.type === "agenda.reminder.acknowledged") {
    if (chatWorkspace() !== "business") return;
    state.reminderItems.delete(event.payload?.event_id);
    renderAgendaReminder();
    return;
  }
  if (event.type === "agenda.changed") {
    if (chatWorkspace() !== "business") return;
    if (state.activeView === "agenda") loadAgenda();
    loadDueReminders();
    return;
  }
  handleChatEvent(event);
}

function connectEvents() {
  if (state.websocket && state.websocket.readyState <= WebSocket.OPEN) return;
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${window.location.host}/api/v1/events`);
  state.websocket = socket;

  socket.addEventListener("open", () => {
    setConnected(true);
    state.reconnectDelay = 800;
  });
  socket.addEventListener("message", (message) => {
    try {
      const event = JSON.parse(message.data);
      if (event.type !== "system.connected" && event.type !== "pong") handleServerEvent(event);
    } catch (_error) {
      // Ignore malformed local events and keep the connection alive.
    }
  });
  socket.addEventListener("close", () => {
    setConnected(false);
    if (!state.currentUser) return;
    window.setTimeout(connectEvents, state.reconnectDelay);
    state.reconnectDelay = Math.min(state.reconnectDelay * 1.7, 8000);
  });
  socket.addEventListener("error", () => socket.close());
}

async function loadSession() {
  try {
    const data = await api("/session");
    const company = data.company || {};
    elements.companyLabel.textContent = company.name || "Celsius Project AI";
    // Preserve the reference home screen copy; tenant identity stays in the topbar.
  } catch (error) {
    showToast(error.message, "error");
  }
}

function bindEvents() {
  window.CelsiusEducation?.init(api, showToast);
  elements.educationNavItems.forEach((button) => {
    button.addEventListener("click", () => showView("education", button.dataset.educationKind));
  });
  elements.settingsProductModeApply.addEventListener("click", () => {
    if (!setProductMode(elements.settingsProductMode.value)) return;
    closeSettingsDialog();
    showToast(state.productMode === "education" ? "Celsius Educação ativado." : "Celsius Empresarial ativado.");
  });
  document.querySelector("#whatsapp-button").addEventListener("click", openWhatsAppDialog);
  document.querySelector("#whatsapp-close").addEventListener("click", () => document.querySelector("#whatsapp-dialog").close());
  document.querySelector("#whatsapp-dialog").addEventListener("close", () => {
    window.clearInterval(state.whatsappPollTimer);
    state.whatsappPollTimer = null;
    document.querySelector("#whatsapp-qr").removeAttribute("src");
  });
  document.querySelector("#whatsapp-connect").addEventListener("click", () => updateWhatsAppConnection("connect"));
  document.querySelector("#whatsapp-pause").addEventListener("click", () => updateWhatsAppConnection("pause"));
  document.querySelector("#whatsapp-self-chat-send").addEventListener("click", async () => {
    const button = document.querySelector("#whatsapp-self-chat-send");
    button.disabled = true;
    try {
      await api("/whatsapp/self-chat", {method: "POST"});
      await refreshWhatsAppConnection();
    } catch (error) {
      document.querySelector("#whatsapp-status").textContent = error.message;
    } finally { button.disabled = false; }
  });
  for (const [id, enabled] of [["whatsapp-education-add", true], ["whatsapp-education-remove", false]]) {
    document.querySelector(`#${id}`).addEventListener("click", async () => {
      const button = document.querySelector(`#${id}`);
      const phone = document.querySelector("#whatsapp-education-phone").value.trim();
      button.disabled = true;
      try {
        await api("/whatsapp/education-contact", {
          method: "POST",
          json: {phone, enabled},
        });
        await refreshWhatsAppConnection();
      } catch (error) {
        document.querySelector("#whatsapp-status").textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
  }
  document.querySelector("#sidebar-customize").addEventListener("click", openSidebarPreferences);
  const sidebarPreferencesDialog = document.querySelector("#sidebar-preferences-dialog");
  for (const id of ["sidebar-preferences-close", "sidebar-preferences-cancel"]) {
    document.getElementById(id).addEventListener("click", () => sidebarPreferencesDialog.close());
  }
  document.querySelector("#sidebar-preferences-form").addEventListener("submit", saveSidebarPreferences);
  document.querySelectorAll("[data-sidebar-preset]").forEach(button => {
    button.addEventListener("click", () => applySidebarPreset(button.dataset.sidebarPreset));
  });
  for (const [id, visible] of [["sidebar-hide-modules", false], ["sidebar-show-modules", true]]) {
    document.getElementById(id).addEventListener("click", () => {
      state.sidebarModuleDraft.filter(item => sidebarModuleIds.includes(item.id) && item.enabled)
        .forEach(item => { item.sidebar_visible = visible; });
      renderSidebarModuleChoices();
    });
  }
  elements.themeButtons.forEach((button) => {
    button.addEventListener("click", () => setTheme(button.dataset.themeOption));
  });
  elements.mobilePairButton.addEventListener("click", openMobilePairing);
  elements.mobilePairClose.addEventListener("click", () => elements.mobilePairDialog.close());
  elements.mobilePairDone.addEventListener("click", () => elements.mobilePairDialog.close());
  elements.mobilePairCopy.addEventListener("click", copyMobilePairingLink);
  elements.mobilePairDialog.addEventListener("click", (event) => {
    if (event.target === elements.mobilePairDialog) elements.mobilePairDialog.close();
  });
  document.getElementById("jarvis-close").addEventListener("click", () => setJarvisEnabled(false));
  elements.jarvisSound.addEventListener("click", toggleJarvisAmbientSound);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      stopJarvisAmbientSound();
      if (state.jarvisMicrophoneOwned) cancelVoiceInput();
    }
    syncAudioVisualMeter();
    syncJarvisConversation();
  });
  elements.jarvisMicrophone.addEventListener("click", toggleJarvisConversation);
  elements.jarvisSpeaker.addEventListener("click", () => setVoiceEnabled(!state.voiceEnabled));
  elements.jarvisInterrupt.addEventListener("click", interruptJarvis);
  window.addEventListener("pagehide", () => { setJarvisEnabled(false); stopJarvisOutputMeter(); });
  elements.menuButton.addEventListener("click", handleMenuButton);
  if (elements.settingsBtn) {
    elements.settingsBtn.addEventListener("click", openSettingsDialog);
  }
  if (elements.settingsClose) {
    elements.settingsClose.addEventListener("click", closeSettingsDialog);
  }
  if (elements.settingsCancel) {
    elements.settingsCancel.addEventListener("click", closeSettingsDialog);
  }
  if (elements.settingsSave) {
    elements.settingsSave.addEventListener("click", saveSettings);
  }
  if (elements.settingsForm) {
    elements.settingsForm.addEventListener("submit", saveSettings);
  }
  if (elements.settingsSuggestModules) {
    elements.settingsSuggestModules.addEventListener("click", suggestModulesBySegment);
  }
  if (elements.settingsDialog) {
    elements.settingsDialog.addEventListener("close", stopVoicePreview);
    elements.settingsDialog.addEventListener("click", (event) => {
      if (event.target === elements.settingsDialog) closeSettingsDialog();
    });
  }
  document.getElementById("settings-voice-preview").addEventListener("click", previewVoice);
  elements.sidebarCollapse.addEventListener("click", toggleSidebarCollapsed);
  elements.sidebarClose.addEventListener("click", closeSidebar);
  elements.backdrop.addEventListener("click", closeSidebar);
  elements.newChat.addEventListener("click", resetConversation);
  elements.chatButton.addEventListener("click", () => showView("chat"));
  elements.agendaButton.addEventListener("click", () => showView("agenda"));
  elements.documentsButton.addEventListener("click", () => showView("documents"));
  elements.customersButton.addEventListener("click", () => showView("customers"));
  elements.suppliersButton.addEventListener("click", () => showView("suppliers"));
  elements.inventoryButton.addEventListener("click", () => showView("inventory"));
  elements.productsButton.addEventListener("click", () => showView("products_services"));
  elements.quotesButton.addEventListener("click", () => showView("quotes"));
  elements.reportsButton.addEventListener("click", () => showView("reports"));
  elements.casesButton.addEventListener("click", () => showView("cases_deadlines"));
  elements.refreshConversations.addEventListener("click", loadConversations);
  elements.memoryButton.addEventListener("click", openMemories);
  elements.memoryClose.addEventListener("click", () => elements.memoryDialog.close());
  elements.memoryForm.addEventListener("submit", saveMemory);
  elements.memoryDialog.addEventListener("click", (event) => {
    if (event.target === elements.memoryDialog) elements.memoryDialog.close();
  });
  elements.agendaRefresh.addEventListener("click", loadAgenda);
  elements.agendaAdd.addEventListener("click", () => openAgendaDialog());
  elements.agendaSearch.addEventListener("input", scheduleAgendaSearch);
  elements.agendaStatusFilter.addEventListener("change", () => loadAgenda({ offset: 0 }));
  elements.agendaPrevious.addEventListener("click", () => {
    if (!state.agendaPage.loading) loadAgenda({ offset: Math.max(0, state.agendaPage.offset - state.agendaPage.limit) });
  });
  elements.agendaNext.addEventListener("click", () => {
    if (state.agendaPage.hasMore && !state.agendaPage.loading) {
      loadAgenda({ offset: state.agendaPage.offset + state.agendaPage.limit });
    }
  });
  elements.agendaCancelRead.addEventListener("click", cancelAgendaRead);
  elements.agendaForm.addEventListener("submit", saveAgendaItem);
  elements.agendaClose.addEventListener("click", () => elements.agendaDialog.close());
  elements.agendaCancel.addEventListener("click", () => elements.agendaDialog.close());
  elements.agendaDialog.addEventListener("click", (event) => {
    if (event.target === elements.agendaDialog) elements.agendaDialog.close();
  });
  elements.agendaDialog.addEventListener("close", () => {
    state.agendaDialogSequence += 1;
    elements.agendaSave.disabled = false;
  });
  elements.agendaAlertDismiss.addEventListener("click", acknowledgeAgendaReminders);
  elements.documentsRefresh.addEventListener("click", loadDocuments);
  elements.documentsAdd.addEventListener("click", openDocumentsDialog);
  elements.documentsFilter.addEventListener("input", filterDocuments);
  elements.documentsStatusFilter.addEventListener("change", filterDocuments);
  elements.documentsShowUnavailable?.addEventListener("change", filterDocuments);
  elements.documentsPrevious.addEventListener("click", () => moveDocumentsPage(-1));
  elements.documentsNext.addEventListener("click", () => moveDocumentsPage(1));
  elements.knowledgeSearchForm.addEventListener("submit", searchKnowledge);
  elements.knowledgeResultsClose.addEventListener("click", () => {
    elements.knowledgeResults.hidden = true;
  });
  elements.documentsForm.addEventListener("submit", uploadDocuments);
  elements.documentsFiles.addEventListener("change", () => {
    selectDocumentFiles(elements.documentsFiles.files);
  });
  elements.documentsClose.addEventListener("click", () => elements.documentsDialog.close());
  elements.documentsCancel.addEventListener("click", () => elements.documentsDialog.close());
  elements.documentsDialog.addEventListener("click", (event) => {
    if (event.target === elements.documentsDialog) elements.documentsDialog.close();
  });
  elements.relationshipsRefresh.addEventListener("click", () => loadRelationships());
  elements.relationshipsAdd.addEventListener("click", () => openRelationshipDialog());
  elements.relationshipsFilter.addEventListener("input", scheduleRelationshipSearch);
  elements.relationshipsStatusFilter.addEventListener("change", scheduleRelationshipSearch);
  elements.relationshipsPrevious.addEventListener("click", () => {
    const page = state.relationshipPage;
    if (!page.loading) loadRelationships({ offset: Math.max(0, page.offset - page.limit) });
  });
  elements.relationshipsNext.addEventListener("click", () => {
    const page = state.relationshipPage;
    if (!page.loading && page.hasMore) loadRelationships({ offset: page.offset + page.limit });
  });
  elements.relationshipsCancelRead.addEventListener("click", cancelRelationshipRead);
  elements.relationshipForm.addEventListener("submit", saveRelationship);
  elements.relationshipClose.addEventListener("click", closeRelationshipDialog);
  elements.relationshipCancel.addEventListener("click", closeRelationshipDialog);
  elements.relationshipDialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeRelationshipDialog();
  });
  elements.relationshipDialog.addEventListener("click", (event) => {
    if (event.target === elements.relationshipDialog) closeRelationshipDialog();
  });
  elements.inventoryRefresh.addEventListener("click", loadInventory);
  elements.inventoryAdd.addEventListener("click", () => openInventoryDialog());
  elements.inventoryItemsTab.addEventListener("click", () => setInventoryMode("items"));
  elements.inventoryMovementsTab.addEventListener("click", () => setInventoryMode("movements"));
  elements.inventoryFilter.addEventListener("input", renderInventory);
  elements.inventoryHealthFilter.addEventListener("change", renderInventory);
  elements.inventoryForm.addEventListener("submit", saveInventoryItem);
  elements.inventoryClose.addEventListener("click", () => elements.inventoryDialog.close());
  elements.inventoryCancel.addEventListener("click", () => elements.inventoryDialog.close());
  elements.inventoryDialog.addEventListener("click", (event) => {
    if (event.target === elements.inventoryDialog) elements.inventoryDialog.close();
  });
  elements.movementForm.addEventListener("submit", saveMovement);
  elements.movementClose.addEventListener("click", () => elements.movementDialog.close());
  elements.movementCancel.addEventListener("click", () => elements.movementDialog.close());
  elements.movementDialog.addEventListener("click", (event) => {
    if (event.target === elements.movementDialog) elements.movementDialog.close();
  });
  elements.productsRefresh.addEventListener("click", loadProducts);
  elements.productsAdd.addEventListener("click", () => openProductDialog());
  elements.productsFilter.addEventListener("input", renderProducts);
  elements.productsTypeFilter.addEventListener("change", renderProducts);
  elements.productsStatusFilter.addEventListener("change", renderProducts);
  elements.productForm.addEventListener("submit", saveProduct);
  elements.productClose.addEventListener("click", () => elements.productDialog.close());
  elements.productCancel.addEventListener("click", () => elements.productDialog.close());
  elements.productDialog.addEventListener("click", (event) => {
    if (event.target === elements.productDialog) elements.productDialog.close();
  });
  elements.quotesRefresh.addEventListener("click", loadQuotes);
  elements.quotesAdd.addEventListener("click", () => openQuoteDialog());
  elements.retentionOpen.addEventListener("click", openRetentionPreview);
  elements.retentionClose.addEventListener("click", closeRetentionPreview);
  elements.retentionDialog.addEventListener("close", cancelRetentionRequest);
  elements.retentionForm.addEventListener("submit", (event) => {
    event.preventDefault();
    runRetentionPreview(0);
  });
  elements.retentionPrev.addEventListener("click", () => runRetentionPreview(Math.max(0, retentionState.offset - 50)));
  elements.retentionNext.addEventListener("click", () => runRetentionPreview(retentionState.offset + 50));
  elements.quotesFilter.addEventListener("input", renderQuotes);
  elements.quotesStatusFilter.addEventListener("change", renderQuotes);
  elements.quoteForm.addEventListener("submit", saveQuote);
  elements.quoteStructured.addEventListener("change", () => {
    if (elements.quoteStructured.checked) state.quoteEditor.previousValue = elements.quoteValue.value;
    quoteToggleStructured();
  });
  elements.quoteAddLine.addEventListener("click", () => {
    if (elements.quoteStructured.checked) quoteAddRow();
  });
  elements.quoteDialog.addEventListener("close", () => {
    state.quoteDialogSequence += 1;
    elements.quoteSave.disabled = false;
    elements.quoteSave.textContent = "Salvar orcamento";
  });
  elements.quoteClose.addEventListener("click", () => elements.quoteDialog.close());
  elements.quoteCancel.addEventListener("click", () => elements.quoteDialog.close());
  elements.quoteDialog.addEventListener("click", (event) => {
    if (event.target === elements.quoteDialog) elements.quoteDialog.close();
  });
  elements.reportsRefresh.addEventListener("click", loadReports);
  elements.reportsAdd.addEventListener("click", openReportDialog);
  elements.reportsFilter.addEventListener("input", renderReports);
  elements.reportsFormatFilter.addEventListener("change", renderReports);
  elements.reportForm.addEventListener("submit", generateReport);
  elements.reportClose.addEventListener("click", () => elements.reportDialog.close());
  elements.reportCancel.addEventListener("click", () => elements.reportDialog.close());
  elements.reportDialog.addEventListener("click", (event) => {
    if (event.target === elements.reportDialog) elements.reportDialog.close();
  });
  elements.casesRefresh.addEventListener("click", loadCases);
  elements.casesAdd.addEventListener("click", () => openCaseDialog());
  elements.casesFilter.addEventListener("input", renderCases);
  elements.casesPriorityFilter.addEventListener("change", renderCases);
  elements.casesDeadlineFilter.addEventListener("change", renderCases);
  elements.caseForm.addEventListener("submit", saveCase);
  elements.caseClose.addEventListener("click", () => elements.caseDialog.close());
  elements.caseCancel.addEventListener("click", () => elements.caseDialog.close());
  elements.caseDialog.addEventListener("click", (event) => {
    if (event.target === elements.caseDialog) elements.caseDialog.close();
  });
  elements.documentDropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    elements.documentDropzone.classList.add("dragging");
  });
  elements.documentDropzone.addEventListener("dragleave", () => {
    elements.documentDropzone.classList.remove("dragging");
  });
  elements.documentDropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    elements.documentDropzone.classList.remove("dragging");
    selectDocumentFiles(event.dataTransfer.files);
  });
  elements.scrollLatest.addEventListener("click", () => scrollToLatest(true));
  elements.attachButton.addEventListener("click", () => elements.fileInput.click());
  elements.fileInput.addEventListener("change", () => selectFiles(elements.fileInput.files));
  // Detecta novos GGUF copiados ou baixados desde a abertura da página.
  elements.modelSelect.addEventListener("focus", () => { void loadModels(); });
  if (elements.reasoningEffort) {
    const savedEffort = sessionStorage.getItem("celsius-reasoning-effort");
    if (Array.from(elements.reasoningEffort.options).some(option => option.value === savedEffort)) {
      elements.reasoningEffort.value = savedEffort;
    }
    elements.reasoningEffort.addEventListener("change", () => {
      sessionStorage.setItem("celsius-reasoning-effort", elements.reasoningEffort.value);
    });
  }
  elements.modelSelect.addEventListener("change", () => {
    state.modelId = elements.modelSelect.value;
    localStorage.setItem("celsius-model-id", state.modelId);
  });
  if (elements.modeSelect) {
    elements.modeSelect.addEventListener("change", () => {
      const previousWorkspace = chatWorkspace();
      const previousMode = state.agentMode;
      const nextMode = elements.modeSelect.value;
      if (state.productMode === "education" && nextMode !== "escolar") {
        state.agentMode = "escolar";
        elements.modeSelect.value = "escolar";
        showToast("No espaço Educação, use o modo Educação.", "error");
        return;
      }
      if (!parkActiveChat()) {
        elements.modeSelect.value = state.agentMode;
        return;
      }
      state.agentMode = nextMode;
      if (previousWorkspace === "business" && chatWorkspace() === "education") {
        localStorage.setItem(agentModeStorageKey("business"), previousMode || "assistente");
      }
      localStorage.setItem("celsius-agent-mode", state.agentMode);
      localStorage.setItem(agentModeStorageKey(), state.agentMode);
      if (previousWorkspace !== chatWorkspace()) resetConversation();
      if (state.workMode) void loadWorkAutonomyModules();
      loadConversations();
    });
  }
  if (elements.workModeToggle) {
    elements.workModeToggle.addEventListener("click", toggleWorkMode);
  }
  elements.workAutonomyMode?.addEventListener("change", (event) => {
    const selected = event.target.closest('input[name="work-approval-mode"]');
    if (!selected) return;
    state.workApprovalMode = selected.value;
    sessionStorage.setItem(workApprovalStorageKey(), state.workApprovalMode);
    syncWorkAutonomy();
  });
  elements.workAutonomyRevoke?.addEventListener("click", revokeWorkAutonomy);
  // Permission discovery waits until the signed-in account is known.
  elements.workApprovalNotice?.addEventListener("click", () => {
    const card = elements.messages.querySelector('.work-approval:not([data-resolved="true"])');
    card?.scrollIntoView({ behavior: "smooth", block: "center" });
    card?.querySelector("button")?.focus({ preventScroll: true });
  });
  if (elements.workActivityToggle) {
    elements.workActivityToggle.addEventListener("click", toggleWorkActivity);
  }
  if (elements.workDetailsButton) {
    elements.workDetailsButton.addEventListener("click", toggleWorkTaskDetails);
  }
  if (elements.workStop) {
    elements.workStop.addEventListener("click", cancelResponse);
  }
  elements.voiceToggle.addEventListener("change", () => setVoiceEnabled(elements.voiceToggle.checked));
  elements.jarvisToggle.addEventListener("change", () => setJarvisEnabled(elements.jarvisToggle.checked));
  elements.sendButton.addEventListener("click", sendMessage);
  elements.voiceInputButton.addEventListener("click", startVoiceInput);
  elements.input.addEventListener("input", autoResizeInput);
  elements.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendMessage();
    }
  });
  elements.messages.addEventListener("scroll", () => {
    elements.scrollLatest.hidden = isNearBottom();
  });
  elements.loginForm.addEventListener("submit", handleLogin);
  elements.registerForm.addEventListener("submit", handleRegister);
  elements.showRegister.addEventListener("click", (event) => {
    event.preventDefault();
    elements.loginForm.hidden = true;
    elements.registerForm.hidden = false;
  });
  elements.showLogin.addEventListener("click", (event) => {
    event.preventDefault();
    elements.loginForm.hidden = false;
    elements.registerForm.hidden = true;
  });
  elements.adminButton.addEventListener("click", () => showView("admin"));
  elements.adminRefresh.addEventListener("click", loadAdminDashboard);
  elements.adminAddUser.addEventListener("click", () => {
    elements.loginScreen.hidden = false;
    elements.appShell.hidden = true;
    elements.loginForm.hidden = true;
    elements.registerForm.hidden = false;
    window.scrollTo(0, 0);
  });
  elements.userAvatarBtn.addEventListener("click", () => {
    elements.userDropdown.hidden = !elements.userDropdown.hidden;
  });
  elements.userProfileBtn.addEventListener("click", () => {
    elements.userDropdown.hidden = true;
    openProfileDialog();
  });
  elements.userLogoutBtn.addEventListener("click", handleLogout);
  document.addEventListener("click", (event) => {
    if (elements.userDropdown && !elements.userDropdown.hidden && !elements.userMenu.contains(event.target)) {
      elements.userDropdown.hidden = true;
    }
  });
  elements.notificationBell.addEventListener("click", toggleNotificationsPanel);
  elements.notificationsClose.addEventListener("click", () => {
    state.notificationsVisible = false;
    elements.notificationsPanel.hidden = true;
  });
  elements.notificationsRefresh.addEventListener("click", () => {
    loadNotifications().then(() => renderNotificationsList());
  });
  elements.notificationsMarkAll.addEventListener("click", markAllNotificationsRead);
  elements.profileClose.addEventListener("click", () => elements.profileDialog.close());
  document.getElementById("profile-devices-refresh")?.addEventListener("click", loadDevices);
  elements.profileDialog.addEventListener("click", (event) => {
    if (event.target === elements.profileDialog) elements.profileDialog.close();
  });
  elements.profileForm.addEventListener("submit", saveProfile);
  elements.profilePasswordForm.addEventListener("submit", saveProfilePassword);
  window.addEventListener("resize", () => {
    if (state.sidebarCollapsed) setSidebarCollapsed(true);
  });
}

/* ============================================
   SETTINGS DIALOG
   ============================================ */

function setFieldValue(el, value) {
  if (!el) return;
  el.value = value ?? "";
}

function setChecked(el, value, defaultValue = false) {
  if (!el) return;
  el.checked = value === undefined || value === null ? defaultValue : Boolean(value);
}

function textValue(el) {
  return ((el && el.value) || "").trim();
}

async function openSettingsDialog() {
  if (!elements.settingsDialog) return;
  elements.settingsProductMode.value = state.productMode;
  let settings;
  try {
    settings = await loadSettingsFromBackend();
  } catch (error) {
    showToast("Nao foi possivel carregar configuracoes: " + (error.message || error), "error");
    return;
  }
  try {
    const customer = settings.customer || {};
    const responseStyle = settings.response || {};
    const voice = settings.voice || {};
    const mobile = settings.mobile || {};
    const notifications = settings.notifications || {};
    const security = settings.security || {};

    // Perfil do cliente/empresa
    setFieldValue(elements.settingsUserName, customer.user_name || "");
    setFieldValue(elements.settingsCompanyName, customer.company_name || "");
    setFieldValue(elements.settingsCompanySector, customer.company_sector || "");
    setFieldValue(elements.settingsCompanySize, customer.company_size || "");
    setFieldValue(elements.settingsCompanyDescription, customer.company_description || "");
    setFieldValue(elements.settingsUserRole, customer.user_role || "");
    setFieldValue(elements.settingsPreferredTone, customer.preferred_tone || "");
    setFieldValue(elements.settingsTimezone, customer.timezone || "America/Sao_Paulo");
    setFieldValue(elements.settingsBusinessContext, customer.business_context || "");
    setFieldValue(elements.settingsMainNeeds, customer.main_needs || "");
    setChecked(elements.settingsOffline, customer.local_offline_required, true);

    // Modo resposta
    setFieldValue(elements.settingsResponseMode, responseStyle.mode || "natural");
    setFieldValue(elements.settingsResponseDetail, responseStyle.detail_level || "equilibrado");
    setFieldValue(
      elements.settingsResponseTemperature,
      responseStyle.temperature ?? 0.45
    );
    setFieldValue(elements.settingsResponseTopP, responseStyle.top_p ?? 0.9);

    // Voz
    setChecked(elements.settingsVoiceEnabled, voice.enabled, true);
    setFieldValue(elements.settingsVoice, voice.voice || "pt-BR-AntonioNeural");
    setFieldValue(elements.settingsVoiceRate, voice.rate || "+5%");
    setFieldValue(elements.settingsVoicePitch, voice.pitch || "-2Hz");
    setFieldValue(elements.settingsVoiceVolume, voice.volume || "+0%");
    try {
      const profiles = (await loadVoiceProfiles()) || [];
      const embedded = Array.isArray(settings.voice_profiles) ? settings.voice_profiles : [];
      const combined = profiles.length ? profiles : embedded;
      populateVoiceProfiles(combined, voice);
    } catch (_voiceError) {
      // Mantem os valores padrao ja preenchidos acima.
    }

    // Acesso pelo celular
    setChecked(elements.settingsMobileEnabled, mobile.enabled, false);
    setChecked(elements.settingsMobileLAN, mobile.allow_lan, false);
    setChecked(elements.settingsMobileVoice, mobile.voice_commands_enabled, true);
    setChecked(elements.settingsMobileHTTPS, mobile.use_https, true);
    setFieldValue(elements.settingsMobilePort, mobile.port ?? 8787);
    setFieldValue(elements.settingsMobileToken, mobile.pairing_token || "");

    // Notificacoes
    setChecked(elements.settingsNotificationsEnabled, notifications.enabled, false);
    setChecked(elements.settingsNotificationsExternal, notifications.external_services_allowed, false);
    setChecked(elements.settingsNotificationsConfirmation, notifications.require_confirmation, true);
    setFieldValue(elements.settingsNotificationChannel, notifications.default_channel || "whatsapp");
    setFieldValue(elements.settingsWhatsAppProvider, notifications.whatsapp_provider || "meta_cloud_api");
    setFieldValue(elements.settingsWhatsAppPhoneId, notifications.whatsapp_phone_number_id || "");
    setFieldValue(elements.settingsWhatsAppTokenEnv, notifications.whatsapp_token_env_var || "");
    setFieldValue(elements.settingsEmailProvider, notifications.email_provider || "");
    setFieldValue(elements.settingsEmailFrom, notifications.email_from || "");
    setFieldValue(elements.settingsSmsProvider, notifications.sms_provider || "");
    setFieldValue(elements.settingsSmsSender, notifications.sms_sender_id || "");

    // Pastas autorizadas
    const roots = Array.isArray(security.allowed_file_roots) ? security.allowed_file_roots : [];
    setFieldValue(elements.settingsAllowedRoots, roots.join("\n"));

    // Modulos da empresa
    renderModulesGrid(settings.modules || {});

    // Informacao de armazenamento
    if (elements.settingsStorageInfo) {
      elements.settingsStorageInfo.textContent =
        "Dados salvos em: data/customer_profile.json e data/celsius_settings.json";
    }

    if (typeof elements.settingsDialog.showModal === "function") {
      if (!elements.settingsDialog.open) elements.settingsDialog.showModal();
    } else {
      elements.settingsDialog.setAttribute("open", "");
    }
  } catch (error) {
    showToast("Falha ao abrir configuracoes: " + (error.message || error), "error");
  }
}

function populateVoiceProfiles(profiles, voice) {
  const select = elements.settingsVoiceProfile;
  if (!select) return;
  const list = Array.isArray(profiles) ? profiles : [];
  if (!list.length) return;
  select.innerHTML = "";
  list.forEach((profile) => {
    const option = document.createElement("option");
    option.value = profile.id || profile.voice || "";
    option.textContent = profile.name || profile.id || profile.voice || option.value;
    option.disabled = profile.experimental === true || profile.available === false;
    for (const key of ["provider", "voice", "rate", "pitch", "volume", "description"]) {
      option.dataset[key] = profile[key] || "";
    }
    if (option.disabled) option.textContent += " — indisponível";
    select.appendChild(option);
  });
  // O segundo seletor usa opções do provedor, incluindo novas vozes locais.
  for (const profile of list) {
    if (!["supertonic3", "chatterbox-v3", "piper"].includes(profile.provider)) continue;
    if ([...elements.settingsVoice.options].some(o => o.value === profile.voice && o.dataset.provider === profile.provider)) continue;
    const option = document.createElement("option");
    option.value = profile.voice;
    option.dataset.provider = profile.provider;
    option.textContent = profile.name;
    option.disabled = profile.available === false;
    elements.settingsVoice.appendChild(option);
  }
  const currentId = voice.profile || voice.voice || "";
  const currentVoice = voice.voice || "";
  const match =
    Array.from(select.options).find((o) => o.value === currentId) ||
    Array.from(select.options).find((o) => o.value === currentVoice);
  if (match) match.selected = true;
  select.onchange = () => { stopVoicePreview(); applyVoiceProfile(true); };
  elements.settingsVoice.onchange = () => {
    const chosen = [...select.options].find(o => o.dataset.voice === elements.settingsVoice.value);
    if (chosen) select.value = chosen.value;
    applyVoiceProfile(false);
  };
  applyVoiceProfile(false);
}

function applyVoiceProfile(reset) {
  const chosen = elements.settingsVoiceProfile.selectedOptions[0];
  if (!chosen) return;
  const selectedProvider = chosen.dataset.provider || "edge-tts";
  const local = selectedProvider !== "edge-tts";
  for (const option of elements.settingsVoice.options) {
    const matches = (option.dataset.provider || "edge-tts") === selectedProvider;
    option.hidden = !matches;
    option.disabled = !matches || chosen.disabled;
  }
  if (reset || elements.settingsVoice.selectedOptions[0]?.disabled) {
    elements.settingsVoice.value = chosen.dataset.voice;
  }
  if (reset) {
    setFieldValue(elements.settingsVoiceRate, chosen.dataset.rate);
    setFieldValue(elements.settingsVoicePitch, chosen.dataset.pitch);
    setFieldValue(elements.settingsVoiceVolume, chosen.dataset.volume);
  }
  elements.settingsVoicePitch.disabled = ["kokoro-onnx", "piper"].includes(selectedProvider);
  elements.settingsVoiceRate.disabled = false;
  document.getElementById("settings-voice-description").textContent = chosen.dataset.description;
  document.getElementById("settings-voice-preview").disabled = chosen.disabled;
}

function stopVoicePreview() {
  const active = state.voicePreviewController || state.voicePreviewAudio;
  state.voicePreviewGeneration++;
  state.voicePreviewController?.abort();
  state.voicePreviewController = null;
  if (state.voicePreviewAudio) {
    state.voicePreviewAudio.onended = null;
    state.voicePreviewAudio.onerror = null;
    state.voicePreviewAudio.pause();
    state.voicePreviewAudio.src = "";
  }
  state.voicePreviewAudio = null;
  if (state.voicePreviewUrl) URL.revokeObjectURL(state.voicePreviewUrl);
  state.voicePreviewUrl = "";
  const button = document.getElementById("settings-voice-preview");
  if (button) button.textContent = "Ouvir prévia";
  const status = document.getElementById("settings-voice-preview-status");
  if (active && status) status.textContent = "Prévia interrompida.";
}

async function previewVoice() {
  if (state.voicePreviewController || state.voicePreviewAudio) {
    stopVoicePreview();
    return;
  }
  const button = document.getElementById("settings-voice-preview");
  const status = document.getElementById("settings-voice-preview-status");
  const controller = new AbortController();
  const generation = ++state.voicePreviewGeneration;
  state.voicePreviewController = controller;
  button.textContent = "Interromper prévia";
  status.textContent = elements.settingsVoiceProfile.selectedOptions[0]?.dataset.provider === "chatterbox-v3"
    ? "Preparando Chatterbox V3… esta voz pode demorar mais de um minuto."
    : "Preparando voz…";
  try {
    const blob = await apiBinary("/voice/synthesize", { method: "POST", signal: controller.signal,
      json: {
        text: "Olá! Eu sou o Celsius. Esta é uma prévia da voz escolhida.",
        profile: elements.settingsVoiceProfile.value,
        rate: textValue(elements.settingsVoiceRate) || "+0%",
        pitch: textValue(elements.settingsVoicePitch) || "+0Hz",
        volume: textValue(elements.settingsVoiceVolume) || "+0%",
      } });
    if (generation !== state.voicePreviewGeneration) return;
    state.voicePreviewController = null;
    state.voicePreviewUrl = URL.createObjectURL(blob);
    const audio = new Audio(state.voicePreviewUrl);
    state.voicePreviewAudio = audio;
    audio.onended = () => { if (generation !== state.voicePreviewGeneration) return; stopVoicePreview(); status.textContent = "Prévia concluída."; };
    audio.onerror = () => { if (generation !== state.voicePreviewGeneration) return; stopVoicePreview(); status.textContent = "Não foi possível reproduzir a prévia."; };
    await audio.play();
    if (generation !== state.voicePreviewGeneration) return;
    status.textContent = "Reproduzindo prévia";
  } catch (error) {
    if (generation !== state.voicePreviewGeneration) return;
    stopVoicePreview();
    status.textContent = controller.signal.aborted ? "Prévia interrompida." : `Voz: ${error.message}`;
  }
}

function loadSettingsFromBackend() {
  return fetch("/api/v1/settings", {
    method: "GET",
    headers: authHeaders()
  }).then(async res => {
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const data = await res.json();
        detail = data.error || data.detail || detail;
      } catch (_parseError) { /* mantem statusText */ }
      throw new Error(detail);
    }
    return res.json();
  });
}

function loadVoiceProfiles() {
  return fetch("/api/v1/voice/profiles", {
    method: "GET",
    headers: authHeaders()
  }).then(async res => {
    if (!res.ok) return [];
    const data = await res.json();
    if (Array.isArray(data)) return data;
    if (Array.isArray(data.profiles)) return data.profiles;
    if (Array.isArray(data.items)) return data.items;
    if (Array.isArray(data.voice_profiles)) return data.voice_profiles;
    return [];
  }).catch(() => []);
}

function renderModulesGrid(modules) {
  const grid = elements.settingsModulesGrid;
  if (!grid) return;
  grid.innerHTML = "";
  const source = modules || {};
  const catalog = Array.isArray(source) ? source : Object.values(source);
  if (!catalog.length) {
    const empty = document.createElement("p");
    empty.className = "settings-hint";
    empty.textContent = "Nenhum modulo disponivel.";
    grid.appendChild(empty);
    return;
  }
  catalog.forEach(module => {
    if (!module || !module.id) return;
    const enabled = module.enabled !== undefined ? module.enabled !== false : module.show_in_sidebar !== false;
    const div = document.createElement("div");
    div.className = "settings-grid";
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = module.mandatory ? true : enabled;
    input.disabled = Boolean(module.mandatory);
    input.dataset.moduleId = module.id;
    input.dataset.moduleName = module.name || module.id;
    const name = document.createElement("span");
    name.textContent = module.name || module.id;
    label.append(input, name);
    div.append(label);
    grid.appendChild(div);
  });
}

function closeSettingsDialog() {
  stopVoicePreview();
  if (elements.settingsDialog && elements.settingsDialog.open) {
    elements.settingsDialog.close();
  }
}

async function saveSettings(event) {
  if (event) event.preventDefault();
  const saveButton = elements.settingsSave;
  const previousLabel = saveButton ? saveButton.textContent : "";
  if (saveButton) {
    saveButton.disabled = true;
    saveButton.textContent = "Salvando...";
  }

  const settingsPayload = {
    customer: {
      user_name: textValue(elements.settingsUserName),
      company_name: textValue(elements.settingsCompanyName),
      company_sector: textValue(elements.settingsCompanySector),
      company_size: textValue(elements.settingsCompanySize),
      company_description: textValue(elements.settingsCompanyDescription),
      user_role: textValue(elements.settingsUserRole),
      preferred_tone: textValue(elements.settingsPreferredTone),
      timezone: textValue(elements.settingsTimezone) || "America/Sao_Paulo",
      business_context: textValue(elements.settingsBusinessContext),
      main_needs: textValue(elements.settingsMainNeeds),
      local_offline_required: Boolean(elements.settingsOffline && elements.settingsOffline.checked),
    },
    response: {
      mode: (elements.settingsResponseMode && elements.settingsResponseMode.value) || "natural",
      detail_level: (elements.settingsResponseDetail && elements.settingsResponseDetail.value) || "equilibrado",
      temperature: parseFloat(elements.settingsResponseTemperature && elements.settingsResponseTemperature.value) || 0.45,
      top_p: parseFloat(elements.settingsResponseTopP && elements.settingsResponseTopP.value) || 0.9,
    },
    voice: {
      enabled: Boolean(elements.settingsVoiceEnabled && elements.settingsVoiceEnabled.checked),
      provider: elements.settingsVoiceProfile.selectedOptions[0]?.dataset.provider || "edge-tts",
      profile: (elements.settingsVoiceProfile && elements.settingsVoiceProfile.value) || "natural_male_br",
      voice: (elements.settingsVoice && elements.settingsVoice.value) || "pt-BR-AntonioNeural",
      rate: textValue(elements.settingsVoiceRate) || "+5%",
      pitch: textValue(elements.settingsVoicePitch) || "-2Hz",
      volume: textValue(elements.settingsVoiceVolume) || "+0%",
    },
    mobile: {
      enabled: Boolean(elements.settingsMobileEnabled && elements.settingsMobileEnabled.checked),
      host: "0.0.0.0",
      port: parseInt((elements.settingsMobilePort && elements.settingsMobilePort.value) || "8787", 10) || 8787,
      pairing_token: textValue(elements.settingsMobileToken),
      allow_lan: Boolean(elements.settingsMobileLAN && elements.settingsMobileLAN.checked),
      voice_commands_enabled: Boolean(elements.settingsMobileVoice && elements.settingsMobileVoice.checked),
      use_https: Boolean(elements.settingsMobileHTTPS && elements.settingsMobileHTTPS.checked),
    },
    notifications: {
      enabled: Boolean(elements.settingsNotificationsEnabled && elements.settingsNotificationsEnabled.checked),
      external_services_allowed: Boolean(elements.settingsNotificationsExternal && elements.settingsNotificationsExternal.checked),
      require_confirmation: elements.settingsNotificationsConfirmation ? Boolean(elements.settingsNotificationsConfirmation.checked) : true,
      default_channel: (elements.settingsNotificationChannel && elements.settingsNotificationChannel.value) || "whatsapp",
      whatsapp_provider: textValue(elements.settingsWhatsAppProvider) || "meta_cloud_api",
      whatsapp_phone_number_id: textValue(elements.settingsWhatsAppPhoneId),
      whatsapp_token_env_var: textValue(elements.settingsWhatsAppTokenEnv),
      email_provider: textValue(elements.settingsEmailProvider),
      email_from: textValue(elements.settingsEmailFrom),
      sms_provider: textValue(elements.settingsSmsProvider),
      sms_sender_id: textValue(elements.settingsSmsSender),
    },
    security: {
      allowed_file_roots: elements.settingsAllowedRoots
        ? textValue(elements.settingsAllowedRoots).split("\n").filter(s => s.trim()).map(s => s.trim())
        : [],
    },
    modules: {}
  };

  // Collect module enabled states from checkboxes
  const moduleCheckboxes = document.querySelectorAll("#settings-modules-grid input[type=checkbox]");
  moduleCheckboxes.forEach(cb => {
    const id = cb.getAttribute("data-module-id");
    if (!id) return;
    if (settingsPayload.modules[id] === undefined) settingsPayload.modules[id] = {};
    settingsPayload.modules[id].id = id;
    settingsPayload.modules[id].name = cb.dataset.moduleName || id;
    settingsPayload.modules[id].enabled = cb.disabled ? true : cb.checked;
  });

  try {
    const res = await fetch("/api/v1/settings", {
      method: "PUT",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(settingsPayload)
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const err = await res.json();
        detail = err.error || err.detail || detail;
      } catch (_parseError) { /* mantem statusText */ }
      showToast("Erro ao salvar configuracoes: " + detail, "error");
      return;
    }
    showToast("Configuracoes salvas com sucesso.", "success");
    closeSettingsDialog();
    await loadVoiceCapabilities();
    window.location.reload();
  } catch (err) {
    showToast("Erro ao salvar configuracoes: " + (err.message || err), "error");
  } finally {
    if (saveButton) {
      saveButton.disabled = false;
      saveButton.textContent = previousLabel || "Salvar alteracoes";
    }
  }
}

function suggestModulesBySegment() {
  const segment = prompt("Digite o segmento da empresa (ex: comercio, industria, servicos):");
  if (segment === null) return;
  const needsRaw = prompt("Digite as necessidades (separadas por virgula, opcional):");
  if (needsRaw === null && segment.trim() === "") return;
  const needs = needsRaw ? needsRaw.split(",").map(s => s.trim()).filter(Boolean) : [];
  fetch("/api/v1/modules/suggest", {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ segment: (segment || "").trim(), needs })
  }).then(async res => {
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const err = await res.json();
        detail = err.error || err.detail || detail;
      } catch (_parseError) { /* mantem statusText */ }
      showToast("Erro ao sugerir modulos: " + detail, "error");
      return;
    }
    const data = await res.json();
    // Check checkboxes based on suggested list
    const suggested = data.suggested || [];
    const checkboxes = document.querySelectorAll("#settings-modules-grid input[type=checkbox]");
    checkboxes.forEach(cb => {
      cb.checked = cb.disabled || suggested.includes(cb.getAttribute("data-module-id"));
    });
    showToast("Sugestao de modulos aplicada.", "info");
  }).catch(err => {
    showToast("Erro ao sugerir modulos: " + (err.message || err), "error");
  });
}

/* ============================================
   USER PROFILE
   ============================================ */

function openProfileDialog() {
  const user = state.currentUser || {};
  elements.profileDisplayLabel.textContent = user.display_name || user.email?.split("@")[0] || "Usuario";
  elements.profileEmail.textContent = user.email || "";
  elements.profileRole.textContent = user.role ? `Acesso: ${profileRoleLabel(user.role)}` : "";
  elements.profileDisplayName.value = user.display_name || "";
  elements.profileError.hidden = true;
  elements.profilePasswordError.hidden = true;
  elements.profilePasswordForm.reset();
  elements.profileDialog.showModal();
  elements.profileDisplayName.focus();
  loadDevices();
}

function renderDevices(items) {
  const list = document.getElementById("profile-devices-list");
  if (!list) return;
  list.replaceChildren();
  for (const device of items) {
    const row = document.createElement("article");
    const title = document.createElement("strong");
    title.textContent = `${device.label || "Dispositivo"}${device.current ? " — Este dispositivo" : ""}`;
    const details = document.createElement("p");
    const expiry = new Date(Number(device.expires_at) * 1000).toLocaleString("pt-BR");
    details.textContent = device.active ? `Acesso até ${expiry}` : "Acesso revogado ou expirado";
    row.append(title, details);
    if (device.active) {
      const actions = document.createElement("div");
      actions.className = "profile-actions";
      const rename = document.createElement("button");
      rename.type = "button";
      rename.className = "secondary-command";
      rename.textContent = "Renomear";
      rename.addEventListener("click", async () => {
        const label = window.prompt("Nome do dispositivo:", device.label || "");
        if (!label?.trim()) return;
        try {
          await api(`/auth/devices/${encodeURIComponent(device.id)}`, { method: "PATCH", json: { label: label.trim() } });
          await loadDevices();
        } catch (error) { showToast(error.message, "error"); }
      });
      const revoke = document.createElement("button");
      revoke.type = "button";
      revoke.className = "secondary-command";
      revoke.textContent = "Revogar acesso";
      revoke.addEventListener("click", async () => {
        if (!window.confirm("Revogar o acesso deste dispositivo? Os outros continuam conectados.")) return;
        revoke.disabled = true;
        try {
          await api(`/auth/devices/${encodeURIComponent(device.id)}`, { method: "DELETE" });
          if (device.current) {
            elements.profileDialog.close();
            showLoginScreen();
            resetConversation();
          } else {
            await loadDevices();
            showToast("Acesso do dispositivo revogado.");
          }
        } catch (error) { revoke.disabled = false; showToast(error.message, "error"); }
      });
      actions.append(rename, revoke);
      row.append(actions);
    }
    list.append(row);
  }
}

async function loadDevices() {
  const status = document.getElementById("profile-devices-status");
  if (!status) return;
  status.textContent = "Consultando dispositivos…";
  try {
    const response = await api("/auth/devices");
    renderDevices(response.items || []);
    status.textContent = `${(response.items || []).length} dispositivo(s) registrado(s).`;
  } catch (error) { status.textContent = error.message || "Não foi possível consultar os dispositivos."; }
}

function profileRoleLabel(role) {
  switch (role) {
    case "admin":
      return "administrador";
    case "manager":
      return "gerente";
    case "viewer":
      return "somente leitura";
    default:
      return "usuario";
  }
}

function roleBadgeLabel(role) {
  switch (role) {
    case "admin":
      return "ADMIN";
    case "manager":
      return "GERENTE";
    case "viewer":
      return "LEITURA";
    case "user":
      return "USUARIO";
    default:
      return "";
  }
}

function renderUserIdentity(user) {
  const displayName = (user && (user.display_name || (user.email || "").split("@")[0])) || "";
  if (elements.userDisplayName) {
    elements.userDisplayName.textContent = displayName;
  }
  const badge = elements.userRoleBadge;
  if (badge) {
    const label = user && user.role ? roleBadgeLabel(user.role) : "";
    badge.textContent = label;
    badge.hidden = !label;
    badge.classList.toggle("is-admin", user && user.role === "admin");
    badge.classList.toggle("is-manager", user && user.role === "manager");
    if (elements.userAvatarBtn) {
      const roleText = user && user.role ? profileRoleLabel(user.role) : "";
      const title = roleText && displayName ? `${displayName} — ${roleText}` : displayName;
      if (title) {
        elements.userAvatarBtn.title = title;
      } else {
        elements.userAvatarBtn.removeAttribute("title");
      }
    }
  }
}

function setProfileSaving(saving) {
  elements.profileSave.disabled = saving;
  elements.profileSave.textContent = saving ? "Salvando..." : "Salvar alteracoes";
}

async function saveProfile(event) {
  event.preventDefault();
  const displayName = elements.profileDisplayName.value.trim();
  if (!displayName) {
    elements.profileError.textContent = "Informe um nome de exibicao.";
    elements.profileError.hidden = false;
    return;
  }
  setProfileSaving(true);
  elements.profileError.hidden = true;
  try {
    const user = await api("/auth/me", {
      method: "PUT",
      json: { display_name: displayName },
    });
    state.currentUser = user;
    renderUserIdentity(user);
    elements.profileDisplayLabel.textContent = user.display_name;
    setProfileSaving(false);
    showToast("Dados do perfil atualizados.");
  } catch (error) {
    elements.profileError.textContent = error.message;
    elements.profileError.hidden = false;
    setProfileSaving(false);
  }
}

function setProfilePasswordSaving(saving) {
  elements.profilePasswordSave.disabled = saving;
  elements.profilePasswordSave.textContent = saving ? "Alterando..." : "Alterar senha";
}

async function saveProfilePassword(event) {
  event.preventDefault();
  const oldPassword = elements.profileOldPassword.value;
  const newPassword = elements.profileNewPassword.value;
  const confirmPassword = elements.profilePasswordConfirm.value;
  if (!oldPassword || !newPassword || newPassword.length < 8) {
    elements.profilePasswordError.textContent = "Informe a senha atual e uma nova senha com pelo menos 8 caracteres.";
    elements.profilePasswordError.hidden = false;
    return;
  }
  if (newPassword !== confirmPassword) {
    elements.profilePasswordError.textContent = "A confirmacao nao confere com a nova senha.";
    elements.profilePasswordError.hidden = false;
    return;
  }
  setProfilePasswordSaving(true);
  elements.profilePasswordError.hidden = true;
  try {
    await api("/auth/me/password", {
      method: "PUT",
      json: { old_password: oldPassword, new_password: newPassword },
    });
    elements.profilePasswordForm.reset();
    setProfilePasswordSaving(false);
    showToast("Senha alterada com sucesso.");
  } catch (error) {
    elements.profilePasswordError.textContent = error.message;
    elements.profilePasswordError.hidden = false;
    setProfilePasswordSaving(false);
  }
}

/* ============================================
   AUTH
   ============================================ */

function showLoginScreen() {
  state.documentRecoveryRequest?.controller?.abort();
  state.documentRecoveryRequest = null;
  state.documentRecoveryEnabled = false;
  state.documentCompletionEnabled = false;
  state.documentLoad?.controller?.abort();
  state.documentLoad = null;
  state.documentLoadSequence = Number(state.documentLoadSequence || 0) + 1;
  state.documentItems = [];
  if (typeof renderDocuments === "function") renderDocuments();
  setJarvisEnabled(false);
  cancelVoiceInput();
  // Never carry an elevated approval choice into another signed-in account.
  state.workApprovalMode = "ask";
  state.workAccessModules = [];
  clearWorkspaceAutonomyPreferences(state.currentUser?.id || "local");
  syncWorkAutonomy();
  if (typeof stopVoicePreview === "function") stopVoicePreview();
  if (typeof clearBackgroundChats === "function") clearBackgroundChats();
  state.chatNavigationSequence = Number(state.chatNavigationSequence || 0) + 1;
  state.relationshipAccessSuspended = true;
  resetRelationshipView();
  resetAgendaView({ clearReminders: true });
  resetQuoteEditor();
  state.quoteLoadSequence += 1;
  state.quoteItems = [];
  state.authToken = "";
  state.currentUser = null;
  renderUserIdentity(null);
  if (state.websocket) {
    state.websocket.close();
    state.websocket = null;
  }
  localStorage.removeItem("celsius_auth_token");
  elements.loginScreen.hidden = false;
  elements.appShell.hidden = true;
  elements.loginForm.hidden = false;
  elements.registerForm.hidden = true;
  elements.loginError.hidden = true;
  elements.registerError.hidden = true;
}

function showAppScreen() {
  elements.loginScreen.hidden = true;
  elements.appShell.hidden = false;
}

function storeTokens(accessToken) {
  state.authToken = accessToken || "";
  localStorage.removeItem("celsius_auth_token");
}

async function handleLogin(event) {
  event.preventDefault();
  const email = elements.loginEmail.value.trim();
  const password = elements.loginPassword.value;
  if (!email || !password) {
    elements.loginError.textContent = "Preencha email e senha.";
    elements.loginError.hidden = false;
    return;
  }
  try {
    const data = await api("/auth/login", {
      method: "POST",
      json: { email, password },
    });
    storeTokens(data.access_token);
    elements.loginForm.reset();
    await enterApp();
  } catch (error) {
    elements.loginError.textContent = error.message;
    elements.loginError.hidden = false;
  }
}

async function handleRegister(event) {
  event.preventDefault();
  const displayName = elements.registerName.value.trim();
  const email = elements.registerEmail.value.trim();
  const password = elements.registerPassword.value;
  if (!email || !password || password.length < 8) {
    elements.registerError.textContent = "Informe email valido e senha com pelo menos 8 caracteres.";
    elements.registerError.hidden = false;
    return;
  }
  try {
    const addingUser = Boolean(state.currentUser && state.currentUser.role === "admin");
    await api("/auth/register", {
      method: "POST",
      json: { email, password, display_name: displayName },
    });
    if (addingUser) {
      elements.registerForm.reset();
      showAppScreen();
      await loadAdminDashboard();
      showToast("Usuario criado.", "success");
      return;
    }
    const data = await api("/auth/login", {
      method: "POST",
      json: { email, password },
    });
    storeTokens(data.access_token);
    elements.registerForm.reset();
    await enterApp();
  } catch (error) {
    elements.registerError.textContent = error.message;
    elements.registerError.hidden = false;
  }
}

async function handleLogout() {
  state.relationshipAccessSuspended = true;
  resetRelationshipView();
  try {
    await api("/auth/logout", { method: "POST" });
  } catch (_error) {
    // Ignore logout API errors; clear local state regardless.
  }
  showLoginScreen();
  if (elements.userDropdown) elements.userDropdown.hidden = true;
  resetConversation();
}

async function enterApp() {
  state.relationshipAccessSuspended = false;
  showAppScreen();
  elements.userDropdown.hidden = true;
  elements.adminButton.hidden = true;
  state.adminVisible = false;
  try {
    const user = await api("/auth/me");
    state.currentUser = user;
    renderUserIdentity(user);
    if (user.role === "admin") {
      elements.adminButton.hidden = false;
      state.adminVisible = true;
    }
  } catch (_error) {
    // If /auth/me fails, keep the app usable and just hide admin.
  }
  setProductMode(localStorage.getItem(productModeStorageKey()) || "education", false);
  await Promise.all([
    loadSession(),
    loadModels(),
    loadVoiceCapabilities(),
    loadAgentModes(),
  ]);
  connectEvents();
  elements.input.focus();
}

/* ============================================
   ADMIN DASHBOARD
   ============================================ */

async function loadAdminDashboard() {
  try {
    const [stats, userActivity, activity, health, decisions] = await Promise.all([
      api("/admin/dashboard/stats"),
      api("/admin/dashboard/users"),
      api("/admin/dashboard/activity?limit=15"),
      api("/admin/dashboard/health"),
      api("/admin/dashboard/decisions"),
    ]);
    elements.adminUsers.textContent = String(stats.total_users);
    elements.adminConversations.textContent = String(stats.total_conversations);
    elements.adminMessages.textContent = String(stats.total_messages);
    elements.adminStorage.textContent = `${stats.storage_used_mb || 0} MB`;
    elements.adminSummary.textContent = `${stats.active_users} usuarios ativos de ${stats.total_users}, ${stats.admin_users} administradores`;
    renderAdminUserActivity(userActivity || []);
    renderAdminRecentActivity(activity || []);
    renderAdminHealth(health);
    renderAdminDecisions(decisions || {});
    await loadAdminUsersTable();
  } catch (error) {
    showToast(`Admin: ${error.message}`, "error");
  }
}

function renderAdminUserActivity(users) {
  elements.adminUserList.innerHTML = "";
  users.slice(0, 8).forEach((user) => {
    const item = document.createElement("div");
    item.className = "admin-user-item";
    item.innerHTML = `
      <div class="user-info">
        <span class="user-email"></span>
        <span class="user-stats"></span>
      </div>
      <span class="user-role ${user.role || "user"}"></span>`;
    item.querySelector(".user-email").textContent = user.display_name || user.email;
    item.querySelector(".user-stats").textContent = `${user.message_count} msgs em ${user.conversation_count} conversas`;
    item.querySelector(".user-role").textContent = user.role || "user";
    elements.adminUserList.appendChild(item);
  });
  if (!(users || []).length) {
    elements.adminUserList.innerHTML = '<p class="muted-note">Nenhum usuario registrado.</p>';
  }
}

function renderAdminRecentActivity(activities) {
  elements.adminActivityList.innerHTML = "";
  (activities || []).forEach((entry) => {
    const item = document.createElement("div");
    item.className = "admin-activity-item";
    item.innerHTML = '<span class="activity-path"></span><div class="activity-time"></div>';
    item.querySelector(".activity-path").textContent = entry.description || entry.activity_type || "";
    item.querySelector(".activity-time").textContent = entry.timestamp || "";
    elements.adminActivityList.appendChild(item);
  });
  if (!(activities || []).length) {
    elements.adminActivityList.innerHTML = '<p class="muted-note">Sem atividade recente.</p>';
  }
}

function renderAdminHealth(health) {
  elements.adminHealth.innerHTML = "";
  const items = [
    ["Status", health.status || "unknown", health.status === "healthy" ? "ok" : "warn"],
    ["Diretorio de dados", health.data_dir_exists ? "ok" : "ausente", health.data_dir_exists ? "ok" : "error"],
    ["Usuarios", health.users_dir_exists ? "ok" : "ausente", health.users_dir_exists ? "ok" : "error"],
    ["Conversas", health.conversations_dir_exists ? "ok" : "ausente", health.conversations_dir_exists ? "ok" : "error"],
    ["Relatorios", health.reports_dir_exists ? "ok" : "ausente", health.reports_dir_exists ? "ok" : "error"],
  ];
  items.forEach(([label, value, cls]) => {
    const row = document.createElement("div");
    row.className = "admin-health-item";
    row.innerHTML = `<span class="health-label"></span><span class="health-status"><span class="health-dot ${cls}"></span><span></span></span>`;
    row.querySelector(".health-label").textContent = label;
    row.querySelector(".health-status span:last-child").textContent = value;
    elements.adminHealth.appendChild(row);
  });
}

function fmtPercent(value) {
  const n = Number(value) || 0;
  return `${(n * 100).toFixed(1)}%`;
}

function renderAdminDecisions(decisions) {
  const enabled = Boolean(decisions.enabled);
  const dot = enabled ? "ok" : "warn";
  elements.adminDecisionEnabled.textContent = enabled ? "ativada" : "desativada";
  elements.adminDecisionEnabled.closest(".health-status").querySelector(".health-dot").className = `health-dot ${dot}`;

  const fallbackRate = Number(decisions.fallback_rate) || 0;
  const latency = decisions.latency_ms || {};
  const requests = decisions.requests_total || {};
  const ok = Number(requests.ok) || 0;
  const error = Number(requests.error) || 0;

  elements.adminDecisionOutcomes.textContent = `${Number(decisions.total_outcomes) || 0} (${fmtPercent(
    1 - fallbackRate,
  )} ok)` || "--";
  elements.adminDecisionFallbacks.textContent = `${Number(decisions.total_provider_fallbacks) || 0} (${fmtPercent(
    fallbackRate,
  )})`;
  elements.adminDecisionRequests.textContent = `${ok} / ${error}`;
  elements.adminDecisionLatency.textContent = `${latency.p95_ms || 0} ms`;

  elements.adminDecisionKinds.innerHTML = "";
  const byKind = decisions.by_kind || {};
  const records = Object.keys(byKind).sort();
  if (!records.length) {
    elements.adminDecisionKinds.innerHTML = '<p class="muted-note">Nenhum resultado registrado.</p>';
    return;
  }
  records.forEach((kind) => {
    const item = byKind[kind];
    const row = document.createElement("div");
    row.className = "admin-activity-item";
    row.innerHTML =
      '<span class="activity-path"></span><div class="activity-time"></div>';
    row.querySelector(".activity-path").textContent =
      `${kind}: ${Number(item.n) || 0} (aprovacao ${fmtPercent(item.rate)})`;
    row.querySelector(".activity-time").textContent = `media ${Number(item.mean_value) || 0}`;
    elements.adminDecisionKinds.appendChild(row);
  });
}

async function loadAdminUsersTable() {
  try {
    const users = await api("/auth/users");
    elements.adminUsersList.innerHTML = "";
    (users || []).forEach((user) => {
      const row = document.createElement("tr");
      const statusLabel = user.is_active ? "Ativo" : "Inativo";
      const roleLabel = user.role || "user";
      row.innerHTML = `
        <td><strong></strong><span class="cell-sub"></span></td>
        <td><span class="user-role ${roleLabel}"></span></td>
        <td></td>
        <td class="cell-time"></td>
        <td><button class="icon-button compact admin-toggle-user" type="button" title="Desativar/Reativar"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 0-2.34 5.66M20 4v7h-7"/></svg></button></td>`;
      row.querySelector("strong").textContent = user.display_name || user.email;
      row.querySelector(".cell-sub").textContent = user.email;
      row.querySelector(".user-role").textContent = roleLabel;
      row.querySelectorAll("td")[2].textContent = statusLabel;
      row.querySelector(".cell-time").textContent = user.last_login || "Nunca";
      const toggleBtn = row.querySelector(".admin-toggle-user");
      toggleBtn.addEventListener("click", async () => {
        try {
          await api(`/auth/users/${user.id}`, {
            method: "PUT",
            json: { is_active: !user.is_active },
          });
          await loadAdminUsersTable();
          await loadAdminDashboard();
        } catch (error) {
          showToast(`Falha ao atualizar usuario: ${error.message}`, "error");
        }
      });
      elements.adminUsersList.appendChild(row);
    });
  } catch (error) {
    showToast(`Usuarios: ${error.message}`, "error");
  }
}

/* ============================================
   NOTIFICATIONS
   ============================================ */

async function loadNotifications() {
  if (chatWorkspace() !== "business") {
    state.notificationItems = [];
    state.notificationCount = 0;
    elements.notificationBadge.hidden = true;
    elements.notificationsPanel.hidden = true;
    return;
  }
  try {
    const [items, countData] = await Promise.all([
      api("/notifications/?limit=50"),
      api("/notifications/unread-count"),
    ]);
    state.notificationItems = items || [];
    state.notificationCount = (countData && countData.count) || 0;
    elements.notificationBadge.textContent = String(state.notificationCount);
    elements.notificationBadge.hidden = state.notificationCount === 0;
    if (state.notificationsVisible) renderNotificationsList();
  } catch (_error) {
    // Notifications are optional; silence errors during startup.
  }
}

function renderNotificationsList() {
  elements.notificationsList.innerHTML = "";
  elements.notificationsEmpty.hidden = state.notificationItems.length > 0;
  state.notificationItems.forEach((notification) => {
    const item = document.createElement("div");
    item.className = `notification-item${notification.read ? "" : " unread"}`;
    item.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between">
        <span class="notification-title"></span>
        <span class="notification-priority ${notification.priority || "medium"}"></span>
      </div>
      <div class="notification-message"></div>
      <div class="notification-time"></div>`;
    item.querySelector(".notification-title").textContent = notification.title || (notification.type || "Notificacao");
    item.querySelector(".notification-priority").textContent = notification.priority || "medium";
    item.querySelector(".notification-message").textContent = notification.message || "";
    item.querySelector(".notification-time").textContent = notification.created_at || "";
    if (!notification.read) {
      item.addEventListener("click", async () => {
        try {
          await api(`/notifications/${notification.id}/read`, { method: "POST" });
          await loadNotifications();
        } catch (_error) {
          // ignore
        }
      });
    }
    elements.notificationsList.appendChild(item);
  });
}

function toggleNotificationsPanel() {
  state.notificationsVisible = !state.notificationsVisible;
  elements.notificationsPanel.hidden = !state.notificationsVisible;
  if (state.notificationsVisible) {
    loadNotifications().then(() => renderNotificationsList());
  }
}

async function markAllNotificationsRead() {
  try {
    await api("/notifications/read-all", { method: "POST" });
    await loadNotifications();
  } catch (error) {
    showToast(`Notificacoes: ${error.message}`, "error");
  }
}

async function initialize() {
  const savedTheme = localStorage.getItem("celsius-theme-v2");
  const legacyTheme = localStorage.getItem("celsius-theme");
  if (!window.CelsiusAppearance) setTheme(savedTheme || legacyTheme || "light");
  if (localStorage.getItem("celsius-sidebar-collapsed") === "1") setSidebarCollapsed(true);
  syncWorkModeUI();
  bindEvents();
  updateSendState();
  try {
    const user = await api("/auth/me");
    state.currentUser = user;
    renderUserIdentity(user);
    elements.adminButton.hidden = user.role !== "admin";
    state.adminVisible = user.role === "admin";
    setProductMode(localStorage.getItem(productModeStorageKey()) || "education", false);
    showAppScreen();
  } catch (_error) {
    showLoginScreen();
    return;
  }
  await Promise.all([
    loadSession(),
    loadModels(),
    loadVoiceCapabilities(),
    loadAgentModes(),
  ]);
  state.agendaRefreshTimer = window.setInterval(() => {
    if (chatWorkspace() === "business") {
      if (state.activeView === "agenda") refreshAgendaIfIdle();
      if (state.activeView === "documents" || state.documentItems.some((item) => item.status === "Processando")) {
        refreshDocumentsIfIdle();
      }
      if (state.activeView === "customers" || state.activeView === "suppliers") {
        refreshRelationshipsIfIdle();
      }
      if (state.activeView === "inventory") loadInventory();
      if (state.activeView === "products_services") loadProducts();
      loadDueReminders();
      loadNotifications();
    }
    if (state.adminVisible && state.activeView === "admin") loadAdminDashboard();
  }, 15_000);
  connectEvents();
  elements.input.focus();
}

initialize();
