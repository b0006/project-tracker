import { useEffect, useId, useMemo, useState, type ReactNode } from 'react'
import {
  Alert,
  App,
  Button,
  Flex,
  Form,
  Grid,
  Input,
  Segmented,
  Select,
  Typography,
  theme,
} from 'antd'
import {
  adrNumber,
  useCreateDocPageMutation,
  useLazyGetDocPageQuery,
  useListDocTreeQuery,
  useSaveDocPageMutation,
  type DocPage,
} from '@/entities/Doc'
import { useSpecProgressQuery } from '@/entities/Team'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteDoc } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { isReservedDocPath } from '@/shared/lib/docAnchor'
import { translate, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import {
  ADR_PREFIX,
  DEFAULT_PREFIX,
  emptyDocForm,
  followPath,
  isUnchanged,
  toSpecLabel,
  validateDocForm,
  valuesFromPage,
  type DocFormErrors,
  type DocFormValues,
  type DocKind,
} from './docForm'

const { Title, Text } = Typography

interface Props {
  mode: 'create' | 'edit'
  /** The page being edited (edit mode). */
  page?: DocPage
  /** The `/docs/_new` prefill (create mode); a `path` ending in `/` is a prefix to follow. */
  initial?: Partial<DocFormValues>
  /** After a create or a save, with the page's path. */
  onDone: (path: string) => void
  /** Discard draft / Stop editing (after the confirm when something would be lost). */
  onCancel: () => void
}

// The option values (`proposed`, `team`, `adr` …) are server values and never translate; only
// their labels do (`docs.*`).
const STATUS_KEYS: [string, TranslationKey][] = [
  ['proposed', 'docs.statusProposed'],
  ['accepted', 'docs.statusAccepted'],
  ['superseded', 'docs.statusSuperseded'],
]
const VISIBILITY_KEYS: [string, TranslationKey][] = [
  ['team', 'docs.visibilityTeam'],
  ['lead', 'docs.visibilityLead'],
]
const KIND_KEYS: [string, TranslationKey][] = [
  ['page', 'docs.kindPage'],
  ['adr', 'docs.kindAdr'],
]
const statusOptions = (language: Language) =>
  STATUS_KEYS.map(([value, key]) => ({ value, label: translate(language, key) }))
const visibilityOptions = (language: Language) =>
  VISIBILITY_KEYS.map(([value, key]) => ({ value, label: translate(language, key) }))
const kindOptions = (language: Language) =>
  KIND_KEYS.map(([value, key]) => ({ value, label: translate(language, key) }))

const optionLabel = (options: { value: string; label: string }[], value: string | null) =>
  options.find((o) => o.value === value)?.label ?? value ?? ''

/** The starting form of a new page: the prefill, with the path following the title when the
 * prefill is a prefix (or absent), and an ADR starting as Proposed. */
const createStart = (initial: Partial<DocFormValues> = {}) => {
  const given = initial.path
  const follows = !given || given.endsWith('/')
  const prefix = follows ? (given ?? DEFAULT_PREFIX) : DEFAULT_PREFIX
  const values: DocFormValues = { ...emptyDocForm(), ...initial }
  values.path = follows ? followPath(prefix, values.title) : (given ?? '')
  if (values.kind === 'adr' && !values.status) values.status = 'proposed'
  if (values.kind === 'page') values.status = ''
  return { values, prefix, follows }
}

/** The edit-mode start: the loaded page's values; the path is fixed. */
const editStart = (page: DocPage) => ({
  values: valuesFromPage(page),
  prefix: DEFAULT_PREFIX,
  follows: false,
})

/** A save the server refused in a way the form cannot fix by itself. */
type Problem = 'stale' | 'read_only' | null

/**
 * The lead's doc editor (D-05, D-14, D-16, D-19; UI-SPEC "Editor", Interaction Contract 8, U12-U16,
 * U22): it replaces the page view in the content column. Create: Title, Path (following the title
 * until typed in), Kind, Status and Superseded by for an ADR, Spec labels, Visible to, Content with
 * Write / Preview. Edit: the same fields with Path and Kind read-only, plus the change note; Save
 * page sends the revision the form was loaded with.
 *
 * Nothing the lead typed is lost by the editor itself: a stale save (409 `stale_doc`) keeps the
 * form and offers Copy my text before Reload page; Discard draft / Stop editing confirm when
 * something changed; a dirty form registers `beforeunload`. A save with nothing changed sends no
 * request. The client checks the server's rules before sending; the server is the gate.
 */
export const DocEditor = ({ mode, page, initial, onDone, onCancel }: Props) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const phone = screens.md === false
  const baseId = useId()
  const ids = {
    title: `${baseId}-title`,
    path: `${baseId}-path`,
    status: `${baseId}-status`,
    supersededBy: `${baseId}-superseded`,
    specLabels: `${baseId}-labels`,
    body: `${baseId}-body`,
    bodyHelp: `${baseId}-body-help`,
    changeNote: `${baseId}-note`,
  }

  const [start] = useState(() =>
    mode === 'edit' && page ? editStart(page) : createStart(initial),
  )
  const [values, setValues] = useState<DocFormValues>(start.values)
  /** Edit: the version the form was loaded from (Reload page replaces it), and its revision. */
  const [loaded, setLoaded] = useState<DocFormValues>(start.values)
  const [revision, setRevision] = useState(page?.revision ?? 0)
  const [loadedTitle, setLoadedTitle] = useState(page?.title ?? '')
  const [problem, setProblem] = useState<Problem>(null)
  const [prefix, setPrefix] = useState(start.prefix)
  const [pathFollows, setPathFollows] = useState(start.follows)
  const [errors, setErrors] = useState<DocFormErrors>({})
  /** The path a 409 `doc_path_taken` named, for the Open link under the field. */
  const [takenPath, setTakenPath] = useState<string | null>(null)
  const [tab, setTab] = useState<'write' | 'preview'>('write')

  const [createPage, { isLoading: creating }] = useCreateDocPageMutation()
  const [savePage, { isLoading: saving }] = useSaveDocPageMutation()
  const [fetchPage, { isFetching: reloading }] = useLazyGetDocPageQuery()
  const busy = creating || saving || reloading
  const isEdit = mode === 'edit' && page !== undefined

  const { data: tree } = useListDocTreeQuery()
  const { data: specs } = useSpecProgressQuery()

  const supersededOptions = useMemo(
    () =>
      (tree?.pages ?? [])
        .filter((p) => p.kind === 'adr' && p.path !== (page?.path ?? values.path))
        .map((p) => {
          const number = adrNumber(p.path)
          return { value: p.path, label: number ? `${number} · ${p.title}` : p.title }
        }),
    [tree, page?.path, values.path],
  )
  const labelOptions = useMemo(
    () =>
      (specs?.items ?? [])
        .map((s) => s.label)
        .filter((l) => l.startsWith('spec:'))
        .map((l) => ({ value: l, label: l })),
    [specs],
  )

  // Edit: anything the server would version, or a typed note; create: anything typed at all.
  const dirty = isEdit
    ? !isUnchanged(values, loaded) || values.changeNote.trim() !== ''
    : JSON.stringify(values) !== JSON.stringify(start.values)

  // The browser's own "Leave site?" prompt while something typed could be lost (U22).
  useEffect(() => {
    if (!dirty) return
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [dirty])

  const update = (patch: Partial<DocFormValues>) => {
    setValues((v) => ({ ...v, ...patch }))
    setErrors((e) => {
      const next = { ...e }
      for (const key of Object.keys(patch) as (keyof DocFormValues)[]) delete next[key]
      if ('status' in patch) delete next.supersededBy
      return next
    })
  }

  const setTitle = (title: string) =>
    update(pathFollows ? { title, path: followPath(prefix, title) } : { title })

  const setPath = (path: string) => {
    setPathFollows(false)
    setTakenPath(null)
    update({ path })
  }

  const setKind = (kind: DocKind) => {
    const patch: Partial<DocFormValues> = { kind, status: kind === 'adr' ? 'proposed' : '' }
    if (kind === 'page') patch.supersededBy = ''
    if (pathFollows) {
      // ADR moves an untouched prefix to product/adr/; Page moves it back.
      const nextPrefix =
        kind === 'adr' ? ADR_PREFIX : start.prefix === ADR_PREFIX ? DEFAULT_PREFIX : start.prefix
      setPrefix(nextPrefix)
      patch.path = followPath(nextPrefix, values.title)
    }
    update(patch)
  }

  const setLabels = (labels: string[]) =>
    update({ specLabels: [...new Set(labels.map(toSpecLabel).filter((l) => l !== 'spec:'))] })

  /** A server answer that belongs to a field lands there; anything else is a toast. */
  const showServerError = (error: unknown) => {
    const code = getErrorCode(error)
    if (code === 'invalid_doc_path') {
      setErrors({
        path: isReservedDocPath(values.path)
          ? translate(language, 'docs.validatePathReserved')
          : translate(language, 'docs.validatePathRule'),
      })
    } else if (code === 'doc_path_taken') {
      setErrors({ path: translate(language, 'docs.validatePathTaken') })
      setTakenPath(values.path)
    } else if (code === 'invalid_spec_labels') {
      setErrors({ specLabels: errorMessage(code, language) })
    } else if (code === 'invalid_doc_status') {
      setErrors({ status: errorMessage(code, language) })
    } else if (code === 'invalid_doc_title') {
      setErrors({ title: errorMessage(code, language) })
    } else {
      message.error(errorMessage(code, language))
    }
  }

  const create = async () => {
    const found = validateDocForm(values, 'create', language)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const isAdr = values.kind === 'adr'
    try {
      const created = await createPage({
        docCreateRequest: {
          path: values.path,
          title: values.title.trim(),
          body_md: values.body,
          status: isAdr ? values.status : null,
          superseded_by: isAdr && values.status === 'superseded' ? values.supersededBy : null,
          spec_labels: values.specLabels,
          visibility: values.visibility,
        },
      }).unwrap()
      message.success(t('docs.editorCreated', { title: created.title }))
      onDone(created.path)
    } catch (error: unknown) {
      showServerError(error)
    }
  }

  const save = async () => {
    if (!page) return
    const found = validateDocForm(values, 'edit', language)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const nothingToSave = () => {
      message.info(t('docs.editorNoChanges'))
      onCancel()
    }
    if (isUnchanged(values, loaded)) {
      nothingToSave()
      return
    }
    const isAdr = values.kind === 'adr'
    try {
      const result = await savePage({
        pageId: page.id,
        docSaveRequest: {
          title: values.title.trim(),
          body_md: values.body,
          // `null` keeps a plain page's (empty) status; `""` clears superseded-by (05-07).
          status: isAdr ? values.status : null,
          superseded_by: isAdr ? (values.status === 'superseded' ? values.supersededBy : '') : null,
          spec_labels: values.specLabels,
          visibility: values.visibility,
          change_note: values.changeNote.trim() || null,
          revision,
        },
      }).unwrap()
      if (!result.changed) {
        nothingToSave()
        return
      }
      message.success(
        t('docs.editorSaved', { title: result.page.title, version: result.page.version }),
      )
      onDone(result.page.path)
    } catch (error: unknown) {
      const code = getErrorCode(error)
      if (code === 'stale_doc') setProblem('stale')
      else if (code === 'doc_read_only') setProblem('read_only')
      else showServerError(error)
    }
  }

  // Everything the lead typed that Reload would replace: the title, the labels, the change note
  // and the body (WR-08), plus the ADR status, superseded-by and visibility when the lead changed
  // them, which Reload drops silently too (R2 IN-06).
  const myText = () => {
    const adr = values.kind === 'adr'
    const statusChanged = adr && values.status !== loaded.status
    const supersededChanged =
      adr &&
      values.status === 'superseded' &&
      values.supersededBy !== '' &&
      (statusChanged || values.supersededBy !== loaded.supersededBy)
    return [
      t('docs.myTextTitle', { title: values.title }),
      values.specLabels.length > 0
        ? t('docs.myTextLabels', { labels: values.specLabels.join(', ') })
        : null,
      statusChanged
        ? t('docs.myTextStatus', { status: optionLabel(statusOptions(language), values.status) })
        : null,
      supersededChanged ? t('docs.myTextSupersededBy', { path: values.supersededBy }) : null,
      values.visibility !== loaded.visibility
        ? t('docs.myTextVisibleTo', {
            visibility: optionLabel(visibilityOptions(language), values.visibility),
          })
        : null,
      values.changeNote.trim() ? t('docs.myTextNote', { note: values.changeNote.trim() }) : null,
      '',
      values.body,
    ]
      .filter((line) => line !== null)
      .join('\n')
  }

  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(myText())
      message.success(t('docs.textCopied'))
    } catch {
      message.error(t('docs.textCopyFailed'))
    }
  }

  // Reload page: the latest version replaces the form, and its revision is the one sent next.
  const reload = async () => {
    if (!page) return
    try {
      const fresh = await fetchPage({ path: page.path }).unwrap()
      const next = valuesFromPage(fresh)
      setValues(next)
      setLoaded(next)
      setRevision(fresh.revision)
      setLoadedTitle(fresh.title)
      setErrors({})
      setProblem(null)
    } catch (error: unknown) {
      message.error(errorMessage(getErrorCode(error), language))
    }
  }

  // Reload page over a changed form asks first: it replaces every field, not just the body.
  const confirmReload = () => {
    if (!dirty) {
      void reload()
      return
    }
    modal.confirm({
      title: t('docs.confirmReloadTitle'),
      content: t('docs.confirmReloadBody'),
      okText: t('docs.reloadPage'),
      okButtonProps: { danger: true },
      cancelText: t('docs.keepEditing'),
      onOk: () => reload(),
    })
  }

  const leave = () => {
    if (!dirty) {
      onCancel()
      return
    }
    modal.confirm({
      title: t('docs.confirmReloadTitle'),
      content: t('docs.confirmDiscardBody'),
      okText: t('docs.discardChanges'),
      okButtonProps: { danger: true },
      cancelText: t('docs.keepEditing'),
      onOk: () => onCancel(),
    })
  }

  const fieldStatus = (field: keyof DocFormValues) => (errors[field] ? 'error' : undefined)
  const small = { fontSize: token.fontSizeSM }
  const extra = (text: ReactNode) => <span style={small}>{text}</span>

  const pathExtra = (
    <>
      {extra(t('docs.pathHint'))}
      {takenPath && (
        <div>
          <a href={getRouteDoc(takenPath)} target="_blank" rel="noopener noreferrer">
            {t('docs.openPath', { path: `/docs/${takenPath}` })}
          </a>
        </div>
      )}
    </>
  )

  const isAdr = values.kind === 'adr'

  return (
    <div style={{ maxWidth: 760, minWidth: 0 }}>
      <Title level={3} ellipsis={{ tooltip: false }} style={{ marginTop: 0 }}>
        {isEdit ? t('docs.editHeading', { title: loadedTitle }) : t('docs.newPage')}
      </Title>
      {problem === 'stale' && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          title={t('docs.staleSaved')}
          description={t('docs.staleSavedSub')}
          action={
            <Flex gap={8} wrap>
              <Button size="small" onClick={() => void copyText()}>
                {t('docs.copyMyText')}
              </Button>
              <Button size="small" loading={reloading} onClick={confirmReload}>
                {t('docs.reloadPage')}
              </Button>
            </Flex>
          }
        />
      )}
      {problem === 'read_only' && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          title={errorMessage('doc_read_only', language)}
        />
      )}
      <Form layout="vertical" component="div" requiredMark={false}>
        <Form.Item
          label={t('docs.fieldTitle')}
          htmlFor={ids.title}
          validateStatus={fieldStatus('title')}
          help={errors.title}
        >
          <Input
            id={ids.title}
            value={values.title}
            onChange={(e) => setTitle(e.target.value)}
            aria-invalid={errors.title ? true : undefined}
          />
        </Form.Item>

        {isEdit ? (
          <Flex vertical gap={8} style={{ marginBottom: 24 }}>
            <Text>
              <Text type="secondary">{t('docs.fieldPath')} </Text>
              <Text code style={{ overflowWrap: 'anywhere' }}>{`/docs/${page.path}`}</Text>
            </Text>
            <Text>
              <Text type="secondary">{t('docs.fieldKind')} </Text>
              {optionLabel(kindOptions(language), values.kind)}
            </Text>
          </Flex>
        ) : (
          <>
            <Form.Item
              label={t('docs.fieldPath')}
              htmlFor={ids.path}
              validateStatus={fieldStatus('path')}
              help={errors.path}
              extra={pathExtra}
            >
              <Input
                id={ids.path}
                value={values.path}
                placeholder="product/login"
                onChange={(e) => setPath(e.target.value)}
                aria-invalid={errors.path ? true : undefined}
                prefix={
                  <Text type="secondary" style={{ fontFamily: token.fontFamilyCode }}>
                    /docs/
                  </Text>
                }
                style={{ fontFamily: token.fontFamilyCode }}
              />
            </Form.Item>

            <Form.Item label={t('docs.fieldKind')}>
              <Segmented
                options={kindOptions(language)}
                value={values.kind}
                onChange={(kind) => setKind(kind as DocKind)}
                block={phone}
                aria-label={t('docs.fieldKind')}
              />
            </Form.Item>
          </>
        )}

        {isAdr && (
          <Form.Item
            label={t('docs.statusLabel')}
            htmlFor={ids.status}
            validateStatus={fieldStatus('status')}
            help={errors.status}
          >
            <Select
              id={ids.status}
              value={values.status || undefined}
              options={statusOptions(language)}
              onChange={(status) => update({ status })}
              style={{ width: phone ? '100%' : 240 }}
            />
          </Form.Item>
        )}

        {isAdr && values.status === 'superseded' && (
          <Form.Item
            label={t('docs.supersededByLabel')}
            htmlFor={ids.supersededBy}
            validateStatus={fieldStatus('supersededBy')}
            help={errors.supersededBy}
          >
            <Select
              id={ids.supersededBy}
              value={values.supersededBy || undefined}
              options={supersededOptions}
              showSearch={{ optionFilterProp: 'label' }}
              onChange={(supersededBy) => update({ supersededBy })}
              style={{ width: '100%' }}
            />
          </Form.Item>
        )}

        <Form.Item
          label={t('docs.specLabelsLabel')}
          htmlFor={ids.specLabels}
          validateStatus={fieldStatus('specLabels')}
          help={errors.specLabels}
          extra={extra(t('docs.specLabelsHint'))}
        >
          <Select
            id={ids.specLabels}
            mode="tags"
            value={values.specLabels}
            options={labelOptions}
            onChange={setLabels}
            tokenSeparators={[',', ' ']}
            style={{ width: '100%' }}
          />
        </Form.Item>

        <Form.Item label={t('docs.visibleToLabel')} extra={extra(t('docs.visibilityHint'))}>
          <Segmented
            options={visibilityOptions(language)}
            value={values.visibility}
            onChange={(visibility) => update({ visibility: visibility as DocFormValues['visibility'] })}
            block={phone}
            aria-label={t('docs.visibleToLabel')}
          />
        </Form.Item>

        <Form.Item
          label={t('docs.contentLabel')}
          htmlFor={ids.body}
          validateStatus={fieldStatus('body')}
          help={errors.body}
        >
          <Flex vertical gap={8}>
            <Segmented
              options={[
                { value: 'write', label: t('docs.tabWrite') },
                { value: 'preview', label: t('docs.tabPreview') },
              ]}
              value={tab}
              onChange={(next) => setTab(next as 'write' | 'preview')}
              block={phone}
              aria-label={t('docs.contentViewAria')}
            />
            {tab === 'write' ? (
              <MarkdownEditor
                value={values.body}
                onChange={(body) => update({ body })}
                rows={phone ? 12 : 20}
                attachments={false}
                mentions={false}
                id={ids.body}
                describedBy={ids.bodyHelp}
              />
            ) : (
              <div data-testid="doc-preview" style={{ minHeight: 120 }}>
                {values.body.trim() ? (
                  <Markdown headingIds ticketHashRefs={false}>
                    {values.body}
                  </Markdown>
                ) : (
                  <Text type="secondary">{t('docs.previewEmpty')}</Text>
                )}
              </div>
            )}
            <Text id={ids.bodyHelp} type="secondary" style={small}>
              {t('docs.markdownHint')}
            </Text>
          </Flex>
        </Form.Item>

        {isEdit && (
          <Form.Item
            label={t('docs.changeNoteLabel')}
            htmlFor={ids.changeNote}
            validateStatus={fieldStatus('changeNote')}
            help={errors.changeNote}
          >
            <Input
              id={ids.changeNote}
              value={values.changeNote}
              placeholder={t('docs.changeNotePlaceholder')}
              maxLength={200}
              onChange={(e) => update({ changeNote: e.target.value })}
            />
          </Form.Item>
        )}
      </Form>

      <Flex gap={8} wrap>
        {problem === 'read_only' ? (
          // Keyed: a new button, never the Save page one (with its loading icon) re-labelled.
          <Button key="back" onClick={onCancel}>
            {t('docs.backToPage')}
          </Button>
        ) : isEdit ? (
          <>
            <Button
              key="save"
              type="primary"
              loading={saving}
              // After a stale save the next one is a sure 409: Reload page is the way on (WR-08).
              disabled={busy || problem === 'stale'}
              onClick={() => void save()}
            >
              {t('docs.savePage')}
            </Button>
            <Button disabled={busy} onClick={leave}>
              {t('docs.stopEditing')}
            </Button>
          </>
        ) : (
          <>
            <Button type="primary" loading={creating} disabled={busy} onClick={() => void create()}>
              {t('docs.createPage')}
            </Button>
            <Button disabled={busy} onClick={leave}>
              {t('docs.discardDraft')}
            </Button>
          </>
        )}
      </Flex>
    </div>
  )
}
