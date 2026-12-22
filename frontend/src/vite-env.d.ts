/// <reference types="vite/client" />
interface ImportMetaEnv {
  readonly PACKAGE_VERSION: string;

  /** When and from which commit the image was built, empty in development. */
  readonly BUILD: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}