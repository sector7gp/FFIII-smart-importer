const LOCALES = ['localhost', '127.0.0.1', '[::1]']

/** Sin HTTPS, lo que se escribe viaja sin cifrar, salvo que no salga de esta computadora. */
export function viajaSinCifrar({ protocol, hostname }: Pick<Location, 'protocol' | 'hostname'>) {
  return protocol !== 'https:' && !LOCALES.includes(hostname)
}
