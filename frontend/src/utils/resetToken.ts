let resetToken: string | null = null

export const setResetToken = (token: string | null) => {
  resetToken = token
}

export const takeResetToken = (): string | null => {
  const token = resetToken
  resetToken = null
  return token
}