import { useEffect, useId, useMemo, useState, type ReactNode } from 'react'
import { App, Button, Flex, Form, Grid, Input, Segmented, Select, Typography, theme } from 'antd'
import {
  adrNumber,
  useCreateDocPageMutation,
  useListDocTreeQuery,
  type DocPage,
} from '@/entities/Doc'
import { useSpecProgressQuery } from '@/entities/Team'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteDoc } from '@/shared/const/router'
import { isReservedDocPath } from '@/shared/lib/docAnchor'
import { Markdown } from '@/shared/ui/Markdown'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import {
  ADR_PREFIX,
  DEFAULT_PREFIX,
  DOC_COPY,
  emptyDocForm,
  followPath,
  toSpecLabel,
  validateDocForm,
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

const STATUS_OPTIONS = [
  { value: 'proposed', label: 'Proposed' },
  { value: 'accepted', label: 'Accepted' },
  { value: 'superseded', label: 'Superseded' },
]

const VISIBILITY_OPTIONS = [
  { value: 'team', label: 'Everyone' },
  { value: 'lead', label: 'Leads only' },
]

const KIND_OPTIONS = [
  { value: 'page', label: 'Page' },
  { value: 'adr', label: 'ADR' },
]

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

/**
 * The lead's doc editor (D-05, D-14, D-16, D-19; UI-SPEC "Editor", Interaction Contract 8, U12-U16,
 * U22): it replaces the page view in the content column. Create: Title, Path (following the title
 * until typed in), Kind, Status and Superseded by for an ADR, Spec labels, Visible to, Content with
 * Write / Preview. The client checks the server's rules before sending; the server is the gate.
 */
export const DocEditor = ({ mode, page, initial, onDone, onCancel }: Props) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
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
  }

  const [start] = useState(() => createStart(initial))
  const [values, setValues] = useState<DocFormValues>(start.values)
  const [prefix, setPrefix] = useState(start.prefix)
  const [pathFollows, setPathFollows] = useState(start.follows)
  const [errors, setErrors] = useState<DocFormErrors>({})
  /** The path a 409 `doc_path_taken` named, for the Open link under the field. */
  const [takenPath, setTakenPath] = useState<string | null>(null)
  const [tab, setTab] = useState<'write' | 'preview'>('write')

  const [createPage, { isLoading: creating }] = useCreateDocPageMutation()
  const busy = creating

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

  const dirty = JSON.stringify(values) !== JSON.stringify(start.values)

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
      setErrors({ path: isReservedDocPath(values.path) ? DOC_COPY.pathReserved : DOC_COPY.pathRule })
    } else if (code === 'doc_path_taken') {
      setErrors({ path: DOC_COPY.pathTaken })
      setTakenPath(values.path)
    } else if (code === 'invalid_spec_labels') {
      setErrors({ specLabels: errorMessage(code) })
    } else if (code === 'invalid_doc_status') {
      setErrors({ status: errorMessage(code) })
    } else if (code === 'invalid_doc_title') {
      setErrors({ title: errorMessage(code) })
    } else {
      message.error(errorMessage(code))
    }
  }

  const create = async () => {
    const found = validateDocForm(values, 'create')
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
      message.success(`Created ${created.title}.`)
      onDone(created.path)
    } catch (error: unknown) {
      showServerError(error)
    }
  }

  const leave = () => {
    if (!dirty) {
      onCancel()
      return
    }
    modal.confirm({
      title: 'Discard your changes?',
      content: 'What you typed on this page is lost.',
      okText: 'Discard changes',
      okButtonProps: { danger: true },
      cancelText: 'Keep editing',
      onOk: () => onCancel(),
    })
  }

  const fieldStatus = (field: keyof DocFormValues) => (errors[field] ? 'error' : undefined)
  const small = { fontSize: token.fontSizeSM }
  const extra = (text: ReactNode) => <span style={small}>{text}</span>

  const pathExtra = (
    <>
      {extra(
        "Lowercase letters, numbers and dashes, up to 4 parts separated by /. It becomes the page's link and can't be changed later.",
      )}
      {takenPath && (
        <div>
          <a href={getRouteDoc(takenPath)} target="_blank" rel="noopener noreferrer">
            Open /docs/{takenPath}
          </a>
        </div>
      )}
    </>
  )

  const isAdr = values.kind === 'adr'

  return (
    <div style={{ maxWidth: 760, minWidth: 0 }}>
      <Title level={3} style={{ marginTop: 0 }}>
        {mode === 'create' ? 'New page' : `Edit ${page?.title ?? ''}`}
      </Title>
      <Form layout="vertical" component="div" requiredMark={false}>
        <Form.Item
          label="Title"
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

        <Form.Item
          label="Path"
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

        <Form.Item label="Kind">
          <Segmented
            options={KIND_OPTIONS}
            value={values.kind}
            onChange={(kind) => setKind(kind as DocKind)}
            block={phone}
            aria-label="Kind"
          />
        </Form.Item>

        {isAdr && (
          <Form.Item
            label="Status"
            htmlFor={ids.status}
            validateStatus={fieldStatus('status')}
            help={errors.status}
          >
            <Select
              id={ids.status}
              value={values.status || undefined}
              options={STATUS_OPTIONS}
              onChange={(status) => update({ status })}
              style={{ width: phone ? '100%' : 240 }}
            />
          </Form.Item>
        )}

        {isAdr && values.status === 'superseded' && (
          <Form.Item
            label="Superseded by"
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
          label="Spec labels (optional)"
          htmlFor={ids.specLabels}
          validateStatus={fieldStatus('specLabels')}
          help={errors.specLabels}
          extra={extra(
            "Link this page to specs, like spec:login. The Team page's spec progress then links here.",
          )}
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

        <Form.Item
          label="Visible to"
          extra={extra('Leads only pages are hidden from members everywhere.')}
        >
          <Segmented
            options={VISIBILITY_OPTIONS}
            value={values.visibility}
            onChange={(visibility) => update({ visibility: visibility as DocFormValues['visibility'] })}
            block={phone}
            aria-label="Visible to"
          />
        </Form.Item>

        <Form.Item
          label="Content"
          htmlFor={ids.body}
          validateStatus={fieldStatus('body')}
          help={errors.body}
        >
          <Flex vertical gap={8}>
            <Segmented
              options={[
                { value: 'write', label: 'Write' },
                { value: 'preview', label: 'Preview' },
              ]}
              value={tab}
              onChange={(next) => setTab(next as 'write' | 'preview')}
              block={phone}
              aria-label="Content view"
            />
            {tab === 'write' ? (
              <MarkdownEditor
                value={values.body}
                onChange={(body) => update({ body })}
                rows={phone ? 12 : 20}
                attachments={false}
                mentions={false}
                describedBy={ids.bodyHelp}
              />
            ) : (
              <div data-testid="doc-preview" style={{ minHeight: 120 }}>
                {values.body.trim() ? (
                  <Markdown headingIds ticketHashRefs={false}>
                    {values.body}
                  </Markdown>
                ) : (
                  <Text type="secondary">Nothing to preview yet.</Text>
                )}
              </div>
            )}
            <Text id={ids.bodyHelp} type="secondary" style={small}>
              Markdown. Headings become sections with their own links. Images by URL only.
            </Text>
          </Flex>
        </Form.Item>
      </Form>

      <Flex gap={8} wrap>
        <Button type="primary" loading={creating} disabled={busy} onClick={() => void create()}>
          Create page
        </Button>
        <Button disabled={busy} onClick={leave}>
          Discard draft
        </Button>
      </Flex>
    </div>
  )
}
