import { Button, type ButtonProps } from 'antd'

interface ResendConfirmationButtonProps {
  email: string
  size?: ButtonProps['size']
  type?: ButtonProps['type']
}

// RED stub (05.1-12 Task 2): the label only, no request yet.
export const ResendConfirmationButton = ({ size, type }: ResendConfirmationButtonProps) => (
  <Button size={size} type={type}>
    Resend confirmation
  </Button>
)
