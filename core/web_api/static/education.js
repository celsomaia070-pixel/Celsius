(() => {
  "use strict";

  const modules = [
    { id: "students", label: "Estudantes", title: "Novo cadastro", fields: [
      ["school", "Escola", "text"], ["class", "Turma", "text"], ["school_year", "Ano letivo", "text"],
      ["strengths", "Potencialidades e interesses", "textarea"], ["student_voice", "Participação e preferências do estudante", "textarea"],
    ] },
    { id: "cases", label: "Estudo de caso", title: "Novo estudo de caso", fields: [
      ["context", "Contexto escolar e demandas observadas", "textarea"], ["barriers", "Barreiras identificadas", "textarea"],
      ["strengths", "Potencialidades e interesses", "textarea"], ["supports", "Apoios, estratégias e recursos", "textarea"],
      ["family_contributions", "Contribuições da família", "textarea"], ["student_participation", "Participação do estudante", "textarea"],
      ["review_date", "Data de acompanhamento", "date"],
    ] },
    { id: "plans", label: "PAEE e PEI", title: "Novo plano", fields: [
      ["plan_type", "Plano", "select", ["PAEE", "PEI", "Protocolo de atendimento AEE"]], ["period", "Período", "text"],
      ["baseline", "Ponto de partida observado", "textarea"], ["objectives", "Objetivos observáveis", "textarea"],
      ["strategies", "Estratégias e atividades", "textarea"], ["resources", "Recursos e acessibilidade", "textarea"],
      ["evaluation", "Como será acompanhado", "textarea"], ["family_feedback", "Devolutivas à família", "textarea"],
      ["review_date", "Data de revisão", "date"],
    ] },
    { id: "sessions", label: "Atendimentos", title: "Novo registro de atendimento", fields: [
      ["date", "Data", "date"], ["attendance", "Presença", "select", ["Presente", "Ausente", "Reposição"]],
      ["activity", "Atividade realizada", "textarea"], ["adaptations", "Adaptações e recursos usados", "textarea"],
      ["observations", "Observações sobre participação", "textarea"], ["next_steps", "Próximo passo", "textarea"],
    ] },
    { id: "attendance", label: "Agenda e frequência", title: "Novo registro de frequência", fields: [
      ["date", "Data", "date"], ["time", "Horário", "text"], ["status", "Situação", "select", ["Agendado", "Presente", "Ausente", "Remarcado", "Cancelado"]],
      ["reason", "Motivo da ausência (opcional)", "text"], ["collaborative_support", "Apoio colaborativo", "text"], ["notes", "Observações", "textarea"],
    ] },
    { id: "reports", label: "Relatórios", title: "Novo relatório", fields: [
      ["period", "Período", "text"], ["summary", "Síntese pedagógica", "textarea"], ["evidence", "Registros que fundamentam a síntese", "textarea"],
      ["family_feedback", "Devolutiva à família", "textarea"], ["status", "Situação", "select", ["Rascunho", "Revisado", "Finalizado"]],
    ] },
    { id: "documents", label: "Arquivo documental", title: "Novo item documental", fields: [
      ["category", "Tipo de documento", "text"], ["reference_date", "Data do documento", "date"], ["keywords", "Palavras-chave", "text"],
      ["review_date", "Prazo ou revisão", "date"], ["status", "Situação", "select", ["Ativo", "Revisar", "Arquivado"]], ["notes", "Observações", "textarea"],
    ] },
  ];

  const detailModules = [
    { id: "overview", label: "Resumo" },
    { id: "cases", label: "Estudo de caso" },
    { id: "plans", label: "Planos AEE" },
    { id: "sessions", label: "Atendimentos" },
    { id: "attendance", label: "Frequência" },
    { id: "reports", label: "Relatórios" },
    { id: "documents", label: "Documentos" },
  ];

  const state = {
    api: null, toast: null, kind: "students", items: [], students: [], selectedStudent: "", editing: null,
    detailStudentId: "", detailKind: "overview", detailData: {}, detailQuery: "", detailFrom: "", detailTo: "",
  };
  const $ = (selector) => document.querySelector(selector);
  const els = {};
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);

  function moduleById(id) { return modules.find((item) => item.id === id) || modules[0]; }

  function renderTabs() {
    els.tabs.replaceChildren();
    modules.forEach((module) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "education-tab";
      button.dataset.kind = module.id;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", String(module.id === state.kind));
      button.textContent = module.label;
      button.addEventListener("click", () => { state.kind = module.id; refresh(); });
      els.tabs.append(button);
    });
  }

  function fillStudents(select, includeAll = false, selected = "") {
    select.replaceChildren();
    const first = document.createElement("option");
    first.value = "";
    first.textContent = includeAll ? "Todos os estudantes" : "Selecione um estudante";
    select.append(first);
    state.students.forEach((student) => {
      const option = document.createElement("option");
      option.value = student.id;
      option.textContent = student.title;
      option.selected = student.id === selected;
      select.append(option);
    });
  }

  function studentName(id) { return state.students.find((student) => student.id === id)?.title || "Sem estudante vinculado"; }

  async function loadStudents() {
    const data = await state.api("/education/records?kind=students");
    state.students = data.items || [];
    const current = state.selectedStudent;
    fillStudents(els.studentFilter, true, current);
    if (current && !state.students.some((student) => student.id === current)) state.selectedStudent = "";
    els.studentFilter.value = state.selectedStudent;
  }

  function renderRecords() {
    const query = els.search.value.trim().toLocaleLowerCase("pt-BR");
    const records = state.items.filter((item) => !query || JSON.stringify(item).toLocaleLowerCase("pt-BR").includes(query));
    els.records.replaceChildren();
    els.empty.hidden = records.length > 0;
    const descriptions = {
      students: "estudantes", cases: "estudos de caso", plans: "planos", sessions: "atendimentos",
      attendance: "registros de agenda e frequência", reports: "relatórios", documents: "itens documentais",
    };
    els.summary.textContent = `${records.length} ${descriptions[state.kind] || "registros"} nesta visualização.`;
    records.forEach((item) => {
      const card = document.createElement("article");
      card.className = "education-card";
      const fields = Object.entries(item.fields || {}).filter(([, value]) => String(value || "").trim());
      const shown = fields.slice(0, 4);
      const title = state.kind === "students"
        ? `<button class="education-student-name" type="button" data-action="open">${escapeHtml(item.title)}</button>`
        : `<h3>${escapeHtml(item.title)}</h3>`;
      card.innerHTML = `<div class="education-card-top"><div>${title}<small>${state.kind === "students" ? "Abrir ficha individual" : escapeHtml(studentName(item.student_id))}</small></div><span class="education-version-count" title="Versões anteriores">v${Number(item.version_count || 0) + 1}</span></div><div class="education-card-fields">${shown.map(([key, value]) => `<div class="education-card-field"><strong>${escapeHtml(labelFor(key))}</strong><p>${escapeHtml(value)}</p></div>`).join("")}</div><small>Atualizado ${escapeHtml(formatDate(item.updated_at))}</small><div class="education-card-actions"><button type="button" data-action="edit">Editar</button><button type="button" data-action="history">Histórico</button>${state.kind === "documents" && item.fields?.status !== "Arquivado" ? '<button type="button" data-action="archive">Arquivar</button>' : ""}</div>`;
      card.querySelector('[data-action="open"]')?.addEventListener("click", () => openStudent(item));
      card.querySelector('[data-action="edit"]').addEventListener("click", () => openForm(item));
      card.querySelector('[data-action="history"]').addEventListener("click", () => openHistory(item));
      card.querySelector('[data-action="archive"]')?.addEventListener("click", () => archiveDocument(item));
      els.records.append(card);
    });
  }

  function labelFor(key) {
    for (const module of modules) {
      const field = module.fields.find(([id]) => id === key);
      if (field) return field[1];
    }
    return key.replaceAll("_", " ");
  }

  function formatDate(value) {
    const normalized = /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value;
    const date = new Date(normalized);
    return Number.isNaN(date.getTime()) ? "agora" : new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(date);
  }

  function formatSchoolDate(value) {
    if (!value) return "Data não informada";
    const normalized = /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value;
    const parsed = new Date(normalized);
    return Number.isNaN(parsed.getTime())
      ? value
      : new Intl.DateTimeFormat("pt-BR", { dateStyle: "medium" }).format(parsed);
  }

  function detailCount(kind) { return (state.detailData[kind] || []).length; }

  function renderDetailTabs() {
    els.detailTabs.replaceChildren();
    detailModules.forEach((module) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "education-detail-tab";
      button.id = `education-detail-tab-${module.id}`;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", String(module.id === state.detailKind));
      button.setAttribute("aria-controls", "education-detail-records");
      button.textContent = module.label;
      if (module.id !== "overview") {
        const count = document.createElement("span");
        count.className = "education-detail-tab-count";
        count.textContent = String(detailCount(module.id));
        button.append(count);
      }
      button.addEventListener("click", () => {
        state.detailKind = module.id;
        state.kind = module.id === "overview" ? "students" : module.id;
        state.detailQuery = "";
        state.detailFrom = "";
        state.detailTo = "";
        els.detailSearch.value = "";
        els.detailFrom.value = "";
        els.detailTo.value = "";
        renderStudentDetail();
      });
      els.detailTabs.append(button);
    });
  }

  function renderDetailCounts() {
    els.detailCounts.replaceChildren();
    detailModules.filter((module) => module.id !== "overview").forEach((module) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "education-detail-count";
      button.setAttribute("aria-label", `${module.label}: ${detailCount(module.id)} registros`);
      const value = document.createElement("strong");
      value.textContent = String(detailCount(module.id));
      const label = document.createElement("span");
      label.textContent = module.label;
      button.append(value, label);
      button.addEventListener("click", () => {
        state.detailKind = module.id;
        state.kind = module.id;
        renderStudentDetail();
      });
      els.detailCounts.append(button);
    });
  }

  function renderStudentTimeline() {
    const sessions = state.detailData.sessions || [];
    const attendance = state.detailData.attendance || [];
    const byDate = new Map();
    attendance.forEach((item) => {
      const date = item.fields?.date || "";
      const entry = byDate.get(date) || { date, status: item.fields?.status || "", notes: item.fields?.notes || "", sessions: [] };
      byDate.set(date, entry);
    });
    sessions.forEach((item) => {
      const date = item.fields?.date || "";
      const entry = byDate.get(date) || { date, status: "Presente", notes: "", sessions: [] };
      entry.sessions.push(item);
      if (!entry.status) entry.status = "Presente";
      byDate.set(date, entry);
    });
    const entries = [...byDate.values()].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 10);
    els.timelineList.replaceChildren();
    if (!entries.length) {
      const empty = document.createElement("p");
      empty.className = "education-detail-timeline-empty";
      empty.textContent = "Ainda não há atendimentos ou registros de frequência.";
      els.timelineList.append(empty);
      return;
    }
    entries.forEach((entry) => {
      const item = document.createElement("article");
      item.className = "education-timeline-item";
      const marker = document.createElement("span");
      marker.className = "education-timeline-marker";
      marker.setAttribute("aria-hidden", "true");
      const content = document.createElement("div");
      content.className = "education-timeline-content";
      const heading = document.createElement("div");
      heading.className = "education-timeline-heading";
      const date = document.createElement("strong");
      date.textContent = formatSchoolDate(entry.date);
      const status = document.createElement("span");
      status.className = "education-status-chip";
      status.textContent = entry.status || "Registro";
      heading.append(date, status);
      content.append(heading);
      const activity = entry.sessions.map((session) => session.fields?.activity).filter(Boolean).join(" · ");
      if (activity) {
        const summary = document.createElement("p");
        summary.textContent = activity.length > 260 ? `${activity.slice(0, 257)}…` : activity;
        content.append(summary);
      } else if (entry.notes) {
        const summary = document.createElement("p");
        summary.textContent = entry.notes.length > 260 ? `${entry.notes.slice(0, 257)}…` : entry.notes;
        content.append(summary);
      }
      item.append(marker, content);
      els.timelineList.append(item);
    });
  }

  function renderDetailRecord(item) {
    const card = document.createElement("article");
    card.className = "education-detail-card";
    const fields = item.fields || {};
    const header = document.createElement("div");
    header.className = "education-detail-card-header";
    const titleGroup = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = item.title;
    titleGroup.append(title);
    const dateValue = fields.date || fields.reference_date || fields.period || "";
    if (dateValue) {
      const date = document.createElement("p");
      date.className = "education-detail-card-date";
      date.textContent = fields.date || fields.reference_date ? formatSchoolDate(dateValue) : dateValue;
      titleGroup.append(date);
    }
    header.append(titleGroup);
    if (fields.status || fields.attendance) {
      const status = document.createElement("span");
      status.className = "education-status-chip";
      status.textContent = fields.status || fields.attendance;
      header.append(status);
    }
    card.append(header);

    const technical = /^(?:source_file|source_characters|content_part_\d+)$/;
    const visibleFields = Object.entries(fields).filter(([key, value]) => String(value || "").trim() && !technical.test(key));
    if (visibleFields.length) {
      const content = document.createElement("div");
      content.className = "education-detail-card-fields";
      visibleFields.forEach(([key, value]) => {
        const section = document.createElement("section");
        section.className = "education-detail-field";
        const label = document.createElement("h4");
        label.textContent = labelFor(key);
        section.append(label);
        const text = String(value);
        if (text.length > 280) {
          const disclosure = document.createElement("details");
          const summary = document.createElement("summary");
          summary.textContent = `Ver conteúdo completo (${text.length.toLocaleString("pt-BR")} caracteres)`;
          const paragraph = document.createElement("p");
          paragraph.textContent = text;
          disclosure.append(summary, paragraph);
          section.append(disclosure);
        } else {
          const paragraph = document.createElement("p");
          paragraph.textContent = text;
          section.append(paragraph);
        }
        content.append(section);
      });
      card.append(content);
    }

    const sourceParts = Object.entries(fields)
      .filter(([key]) => /^content_part_\d+$/.test(key))
      .sort(([a], [b]) => Number(a.split("_").at(-1)) - Number(b.split("_").at(-1)))
      .map(([, value]) => value);
    if (sourceParts.length) {
      const source = document.createElement("details");
      source.className = "education-detail-source";
      const summary = document.createElement("summary");
      summary.textContent = "Ver protocolo completo";
      const text = document.createElement("pre");
      text.textContent = sourceParts.join("");
      source.append(summary, text);
      card.append(source);
    }

    const actions = document.createElement("div");
    actions.className = "education-detail-card-actions";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Editar";
    edit.addEventListener("click", () => openForm(item));
    const history = document.createElement("button");
    history.type = "button";
    history.textContent = "Histórico";
    history.addEventListener("click", () => openHistory(item));
    actions.append(edit, history);
    if (state.detailKind === "documents" && fields.status !== "Arquivado") {
      const archive = document.createElement("button");
      archive.type = "button";
      archive.textContent = "Arquivar";
      archive.addEventListener("click", () => archiveDocument(item));
      actions.append(archive);
    }
    card.append(actions);
    return card;
  }

  function renderStudentDetail() {
    const student = state.students.find((item) => item.id === state.detailStudentId);
    if (!student) return;
    els.detailName.textContent = student.title;
    const studentFields = student.fields || {};
    els.detailMeta.textContent = [studentFields.class, studentFields.school, studentFields.school_year]
      .filter(Boolean).join(" · ") || "Cadastro escolar";
    const profileSections = [
      ["Potencialidades e interesses", studentFields.strengths],
      ["Participação e preferências", studentFields.student_voice],
    ].filter(([, value]) => String(value || "").trim());
    els.detailProfile.replaceChildren();
    els.detailProfile.hidden = profileSections.length === 0;
    profileSections.forEach(([heading, value]) => {
      const section = document.createElement("section");
      section.className = "education-detail-profile-section";
      const title = document.createElement("h3");
      title.textContent = heading;
      const content = document.createElement("p");
      content.textContent = value;
      section.append(title, content);
      els.detailProfile.append(section);
    });
    els.detailName.tabIndex = -1;
    renderDetailCounts();
    renderDetailTabs();
    const overview = state.detailKind === "overview";
    els.detailFilters.hidden = overview;
    els.timeline.hidden = !overview;
    els.detailRecords.replaceChildren();
    if (overview) {
      els.detailSummary.textContent = "Registros deste estudante, organizados por módulo e data.";
      els.detailEmpty.hidden = true;
      renderStudentTimeline();
      els.detailAdd.textContent = "Novo atendimento";
      return;
    }
    const source = state.detailData[state.detailKind] || [];
    const query = state.detailQuery.trim().toLocaleLowerCase("pt-BR");
    const records = source.filter((item) => {
      const date = item.fields?.date || item.fields?.reference_date || "";
      if (state.detailFrom && date && date < state.detailFrom) return false;
      if (state.detailTo && date && date > state.detailTo) return false;
      if (!query) return true;
      return JSON.stringify(item).toLocaleLowerCase("pt-BR").includes(query);
    }).sort((a, b) => {
      const dateA = a.fields?.date || a.fields?.reference_date || a.updated_at || "";
      const dateB = b.fields?.date || b.fields?.reference_date || b.updated_at || "";
      return dateB.localeCompare(dateA);
    });
    const module = moduleById(state.detailKind);
    els.detailSummary.textContent = `${records.length} de ${source.length} ${module.label.toLocaleLowerCase("pt-BR")} nesta ficha.`;
    els.detailEmpty.hidden = records.length > 0;
    records.forEach((item) => els.detailRecords.append(renderDetailRecord(item)));
    els.detailAdd.textContent = state.detailKind === "documents" ? "Novo documento" : `Novo ${module.label.toLocaleLowerCase("pt-BR")}`;
  }

  async function loadStudentDetail() {
    if (!state.detailStudentId) return;
    const studentId = state.detailStudentId;
    const kinds = detailModules.filter((module) => module.id !== "overview").map((module) => module.id);
    try {
      const results = await Promise.all(kinds.map((kind) =>
        state.api(`/education/records?kind=${kind}&student_id=${encodeURIComponent(studentId)}`)
      ));
      if (state.detailStudentId !== studentId) return;
      state.detailData = Object.fromEntries(kinds.map((kind, index) => [kind, results[index].items || []]));
      renderStudentDetail();
    } catch (error) {
      state.toast(error.message, "error");
    }
  }

  function openStudent(student) {
    state.detailStudentId = student.id;
    state.detailData = {};
    state.detailKind = "overview";
    state.detailQuery = "";
    state.detailFrom = "";
    state.detailTo = "";
    els.detailSearch.value = "";
    els.detailFrom.value = "";
    els.detailTo.value = "";
    els.overview.hidden = true;
    els.studentDetail.hidden = false;
    renderStudentDetail();
    els.detailName.focus();
    loadStudentDetail();
  }

  function closeStudentDetail() {
    state.detailStudentId = "";
    state.detailKind = "overview";
    state.detailData = {};
    state.kind = "students";
    els.studentDetail.hidden = true;
    els.overview.hidden = false;
    renderTabs();
    els.search.focus();
  }

  function addStudentRecord() {
    const kind = state.detailKind === "overview" ? "sessions" : state.detailKind;
    state.kind = kind;
    state.detailKind = kind;
    renderStudentDetail();
    openForm();
  }

  async function refresh() {
    try {
      renderTabs();
      await loadStudents();
      const params = new URLSearchParams({ kind: state.kind });
      const studentId = state.detailStudentId || state.selectedStudent;
      if (studentId && state.kind !== "students") params.set("student_id", studentId);
      const data = await state.api(`/education/records?${params}`);
      state.items = data.items || [];
      els.reportDraft.hidden = state.kind !== "reports";
      renderRecords();
      if (state.detailStudentId) await loadStudentDetail();
    } catch (error) {
      state.toast(error.message, "error");
    }
  }

  function openForm(item = null) {
    state.editing = item;
    const module = moduleById(state.kind);
    els.formTitle.textContent = item ? `Editar · ${module.label}` : module.title;
    els.title.value = item?.title || "";
    els.formStudentWrap.hidden = state.kind === "students" || Boolean(state.detailStudentId);
    fillStudents(els.formStudent, false, item?.student_id || state.detailStudentId || state.selectedStudent);
    els.dynamicFields.replaceChildren();
    module.fields.forEach(([key, label, type, options]) => {
      const wrapper = document.createElement("label");
      wrapper.textContent = label;
      let input;
      if (type === "textarea") {
        input = document.createElement("textarea");
        input.maxLength = 8000;
      } else if (type === "select") {
        input = document.createElement("select");
        const empty = document.createElement("option");
        empty.value = "";
        empty.textContent = "Selecione";
        input.append(empty);
        options.forEach((value) => { const option = document.createElement("option"); option.value = value; option.textContent = value; input.append(option); });
      } else {
        input = document.createElement("input");
        input.type = type;
        input.maxLength = 240;
      }
      input.name = key;
      input.value = item?.fields?.[key] || "";
      wrapper.append(input);
      els.dynamicFields.append(wrapper);
    });
    els.formError.textContent = "";
    els.dialog.showModal();
    els.title.focus();
  }

  async function save(event) {
    event.preventDefault();
    const title = els.title.value.trim();
    if (!title) return;
    const fields = Object.fromEntries([...els.dynamicFields.querySelectorAll("[name]")].map((input) => [input.name, input.value.trim()]));
    const payload = { title, student_id: state.kind === "students" ? "" : els.formStudent.value, fields };
    if (state.kind !== "students" && !payload.student_id) {
      els.formError.textContent = "Selecione o estudante deste registro.";
      return;
    }
    els.save.disabled = true;
    try {
      if (state.editing) await state.api(`/education/records/${state.editing.id}`, { method: "PATCH", json: payload });
      else await state.api("/education/records", { method: "POST", json: { ...payload, kind: state.kind } });
      els.dialog.close();
      state.toast("Registro salvo no espaço de Educação deste computador.");
      await refresh();
    } catch (error) {
      els.formError.textContent = error.message;
    } finally {
      els.save.disabled = false;
    }
  }

  async function openHistory(item) {
    try {
      const data = await state.api(`/education/records/${item.id}/versions`);
      els.historyList.replaceChildren();
      if (!data.items?.length) {
        const note = document.createElement("p");
        note.className = "education-version";
        note.textContent = "Este registro ainda não tem versões anteriores.";
        els.historyList.append(note);
      }
      (data.items || []).forEach((version) => {
        const section = document.createElement("section");
        section.className = "education-version";
        const date = document.createElement("strong");
        date.textContent = `${version.title || "Registro"} · salva em ${formatDate(version.saved_at)}`;
        section.append(date);
        Object.entries(version.fields || version).forEach(([key, value]) => {
          if (["title", "student_id", "saved_at"].includes(key)) return;
          if (!value) return;
          const line = document.createElement("p");
          line.textContent = `${labelFor(key)}: ${value}`;
          section.append(line);
        });
        els.historyList.append(section);
      });
      els.history.showModal();
    } catch (error) { state.toast(error.message, "error"); }
  }

  async function archiveDocument(item) {
    try {
      await state.api(`/education/records/${item.id}`, { method: "PATCH", json: { fields: { status: "Arquivado" } } });
      state.toast("Documento arquivado. O histórico foi preservado.");
      await refresh();
    } catch (error) { state.toast(error.message, "error"); }
  }

  async function createReportDraft() {
    const student = state.selectedStudent ? state.students.find((item) => item.id === state.selectedStudent) : state.students[0];
    if (!student) { state.toast("Cadastre um estudante antes de preparar o relatório.", "error"); return; }
    try {
      const [cases, plans, sessions, attendance] = await Promise.all([
        "cases", "plans", "sessions", "attendance",
      ].map((kind) => state.api(`/education/records?kind=${kind}&student_id=${encodeURIComponent(student.id)}`)));
      const all = [...cases.items || [], ...plans.items || [], ...sessions.items || [], ...attendance.items || []];
      if (!all.length) { state.toast("Ainda não há registros pedagógicos para compor o rascunho.", "error"); return; }
      const period = `Acumulado até ${new Intl.DateTimeFormat("pt-BR").format(new Date())}`;
      const evidence = all.map((item) => `• ${moduleById(item.kind).label}: ${item.title} [registro ${item.id}]`).join("\n");
      const summary = all.map((item) => {
        const text = Object.entries(item.fields || {}).filter(([, value]) => String(value || "").trim())
          .map(([key, value]) => `${labelFor(key)}: ${value}`).join("; ");
        return `${item.title}${text ? ` — ${text}` : ""}`;
      }).join("\n\n");
      await state.api("/education/records", { method: "POST", json: {
        kind: "reports", student_id: student.id, title: `Rascunho pedagógico · ${student.title} · ${period}`,
        fields: {
          period,
          summary: `Rascunho compilado dos registros disponíveis, sem inferir avanços. Confira as datas e revise antes de finalizar.\n\n${summary}`.slice(0, 8000),
          evidence: evidence.slice(0, 8000),
          status: "Rascunho",
        },
      } });
      state.toast("Rascunho criado com referências aos registros existentes.");
      await refresh();
    } catch (error) { state.toast(error.message, "error"); }
  }

  function init(api, toast) {
    state.api = api;
    state.toast = toast;
    els.tabs = $("#education-tabs");
    els.studentFilter = $("#education-student-filter");
    els.search = $("#education-search");
    els.summary = $("#education-summary");
    els.records = $("#education-records");
    els.empty = $("#education-empty");
    els.reportDraft = $("#education-report-draft");
    els.dialog = $("#education-record-dialog");
    els.form = $("#education-record-form");
    els.formTitle = $("#education-form-title");
    els.title = $("#education-title");
    els.formStudent = $("#education-form-student");
    els.formStudentWrap = $("#education-form-student-wrap");
    els.dynamicFields = $("#education-dynamic-fields");
    els.formError = $("#education-form-error");
    els.save = $("#education-form-save");
    els.history = $("#education-history-dialog");
    els.historyList = $("#education-history-list");
    els.overview = $("#education-overview-view");
    els.studentDetail = $("#education-student-detail");
    els.detailName = $("#education-student-name");
    els.detailMeta = $("#education-student-meta");
    els.detailProfile = $("#education-detail-profile");
    els.detailCounts = $("#education-detail-counts");
    els.detailTabs = $("#education-detail-tabs");
    els.detailFilters = $("#education-detail-filters");
    els.detailSearch = $("#education-detail-search");
    els.detailFrom = $("#education-detail-from");
    els.detailTo = $("#education-detail-to");
    els.detailSummary = $("#education-detail-summary");
    els.timeline = $("#education-detail-timeline");
    els.timelineList = $("#education-detail-timeline-list");
    els.detailRecords = $("#education-detail-records");
    els.detailEmpty = $("#education-detail-empty");
    els.detailAdd = $("#education-detail-add");
    $("#education-add").addEventListener("click", () => openForm());
    $("#education-refresh").addEventListener("click", refresh);
    $("#education-report-draft").addEventListener("click", createReportDraft);
    $("#education-detail-back").addEventListener("click", closeStudentDetail);
    els.detailAdd.addEventListener("click", addStudentRecord);
    els.detailSearch.addEventListener("input", () => { state.detailQuery = els.detailSearch.value; renderStudentDetail(); });
    els.detailFrom.addEventListener("change", () => { state.detailFrom = els.detailFrom.value; renderStudentDetail(); });
    els.detailTo.addEventListener("change", () => { state.detailTo = els.detailTo.value; renderStudentDetail(); });
    els.studentFilter.addEventListener("change", () => { state.selectedStudent = els.studentFilter.value; refresh(); });
    els.search.addEventListener("input", renderRecords);
    els.form.addEventListener("submit", save);
    for (const id of ["education-form-close", "education-form-cancel"]) $("#" + id).addEventListener("click", () => els.dialog.close());
    $("#education-history-close").addEventListener("click", () => els.history.close());
    renderTabs();
  }

  function activate(kind) {
    if (modules.some((module) => module.id === kind)) state.kind = kind;
    return refresh();
  }

  window.CelsiusEducation = { init, activate };
})();
