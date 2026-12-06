export type SupportedLanguage = "python" | "nodejs" | "java" | "go" | "dotnet";
export type ConnectionMethod = "sdk" | "collector" | "rest";
export type DeploymentTarget = "docker" | "kubernetes" | "linux_vm" | "aws" | "azure";
export interface DetectedProject {
    cwd: string;
    language: SupportedLanguage | "unknown";
    framework: string;
    evidenceFiles: string[];
    existingConfigFound: boolean;
}
export interface IntegrationOption {
    language: SupportedLanguage;
    frameworks: string[];
    installCommand: string;
    collectorSupported: boolean;
    verifiedSdk: boolean;
}
export interface GeneratedFilePlan {
    relativePath: string;
    description: string;
    content: string;
}
export interface GeneratedConfigResult {
    language: SupportedLanguage;
    framework: string;
    method: ConnectionMethod;
    installCommand: string;
    files: GeneratedFilePlan[];
    instructions: string[];
    rollbackNote: string;
}
export interface ValidationResult {
    valid: boolean;
    errors: string[];
    warnings: string[];
}
export interface ConnectionCheckResult {
    reachable: boolean;
    statusCode: number | null;
    connected: boolean | null;
    detail: string;
    health?: Record<string, unknown>;
}
export declare function listSupportedIntegrations(): IntegrationOption[];
/**
 * Safely detect project language and framework from manifest filenames and package metadata.
 * NEVER reads .env files or secret values.
 */
export declare function detectProject(cwd: string): DetectedProject;
export declare function getIntegrationGuide(language: SupportedLanguage, framework?: string, method?: ConnectionMethod): {
    language: SupportedLanguage;
    framework: string;
    method: ConnectionMethod;
    installCommand: string;
    endpoints: string[];
    requiredEnvVars: string[];
    steps: string[];
};
export declare function generateConfiguration(params: {
    endpoint: string;
    projectId: string;
    serviceName: string;
    environment: string;
    language: SupportedLanguage;
    framework?: string;
    method?: ConnectionMethod;
    deployment?: DeploymentTarget;
}): GeneratedConfigResult;
export declare function validateConfiguration(config: {
    endpoint?: string;
    projectId?: string;
    serviceName?: string;
    language?: string;
    ingestKey?: string;
}): ValidationResult;
export declare function checkConnection(params: {
    endpoint: string;
    accessToken?: string;
    projectId?: string;
}): Promise<ConnectionCheckResult>;
export declare function getTroubleshootingGuide(symptom: string): {
    symptom: string;
    causes: string[];
    actions: string[];
};
