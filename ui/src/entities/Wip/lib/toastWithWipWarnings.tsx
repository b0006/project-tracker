import { App, Flex } from 'antd'

type MessageApi = ReturnType<typeof App.useApp>['message']

/**
 * The one toast after a take, a move or an assignee change (D-07, UI-SPEC §3, U6). No warning
 * lines → the surface's success toast, unchanged. Otherwise one `message.warning` for 6 s whose
 * first line is that success line, then one line per warning. The write is already saved: the
 * toast never undoes or blocks anything.
 */
export const toastWithWipWarnings = (
  message: MessageApi,
  successLine: string,
  warningLines: readonly string[],
) => {
  if (warningLines.length === 0) {
    void message.success(successLine)
    return
  }
  void message.warning({
    content: (
      <Flex vertical gap={4} style={{ display: 'inline-flex', textAlign: 'start' }}>
        {[successLine, ...warningLines].map((line, i) => (
          <span key={i}>{line}</span>
        ))}
      </Flex>
    ),
    duration: 6,
  })
}
