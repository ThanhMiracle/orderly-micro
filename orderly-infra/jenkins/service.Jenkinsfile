// The release job has one source (master) and one destination (gitops).
pipeline {
    agent none
    options {
        disableConcurrentBuilds()
        disableRestartFromStage()
        skipDefaultCheckout(true)
        buildDiscarder(logRotator(numToKeepStr: '50', artifactNumToKeepStr: '20'))
        timestamps()
    }
    stages {
        stage('Prepare release') {
            agent { label 'orderly-release' }
            options { timeout(time: 90, unit: 'MINUTES') }
            stages {
                stage('Trusted checkout') {
                    steps {
                        deleteDir()
                        script {
                            def source = checkout scm
                            env.SOURCE_SHA = source.GIT_COMMIT
                            env.REPO_URL = source.GIT_URL
                            env.IMAGE_TAG = "${env.SOURCE_SHA}-${env.BUILD_NUMBER}"
                            env.IMAGE_REPOSITORY = sh(returnStdout: true, script: '''
                                python3 -c 'import yaml; print(yaml.safe_load(open("orderly-infra/helm/orderly/values-deploy.yaml"))["image"]["repository"])'
                            ''').trim()
                            currentBuild.description = "${params.TARGET} @ ${env.SOURCE_SHA.take(12)}"
                        }
                        sh '''
                            test "$(git rev-parse HEAD)" = "$(git rev-parse refs/remotes/origin/master)"
                            mkdir -p dist
                        '''
                    }
                }
                stage('Validate') {
                    steps { sh 'bash orderly-infra/scripts/validate.sh' }
                }
                stage('Build and test') {
                    when { expression { !(params.TARGET in ['chart', 'rollback']) } }
                    steps { sh 'bash orderly-infra/scripts/release-images.sh build' }
                }
                stage('Publish candidates to Harbor') {
                    when { expression { !(params.TARGET in ['chart', 'rollback']) } }
                    steps {
                        withCredentials([usernamePassword(credentialsId: 'orderly-harbor',
                            usernameVariable: 'REGISTRY_USER', passwordVariable: 'REGISTRY_TOKEN')]) {
                            sh 'bash orderly-infra/scripts/release-images.sh push'
                        }
                    }
                }
                stage('Freeze deployment plan') {
                    steps {
                        withCredentials([gitUsernamePassword(credentialsId: 'orderly-git', gitToolName: 'Default')]) {
                            sh 'python3 orderly-infra/scripts/release.py "$TARGET"'
                        }
                        sh 'kubeconform -strict -summary -kubernetes-version 1.35.0 dist/orderly.yaml'
                        script {
                            env.PLAN_TREE = readFile('dist/tree').trim()
                            env.PLAN_BASE = readFile('dist/base').trim()
                        }
                        archiveArtifacts artifacts: 'dist/*', fingerprint: true
                        stash name: 'reviewed', includes: 'dist/changes.patch,orderly-infra/scripts/promote.sh'
                    }
                }
            }
            post { always { deleteDir() } }
        }
        stage('Admin approval') {
            agent none
            options { timeout(time: 30, unit: 'MINUTES') }
            steps {
                script {
                    // Keep this allowlist in protected source, never in job parameters.
                    def approvers = ['admin']
                    def reviewer = input(
                        message: """Deploy ${params.TARGET} to orderly-lab/orderly?
master: ${env.SOURCE_SHA}
gitops: ${env.PLAN_BASE}
Proposed tree: ${env.PLAN_TREE}
Review dist/changes.patch and dist/orderly.yaml in this build's artifacts.""",
                        ok: 'Approve deployment', submitter: approvers.join(','), submitterParameter: 'APPROVED_BY'
                    )
                    if (!approvers.contains(reviewer)) { error('Unauthorized deployment approver') }
                    env.APPROVED_BY = reviewer.toString()
                    currentBuild.description += " approved by ${env.APPROVED_BY}"
                }
            }
        }
        stage('Commit approved tree') {
            agent { label 'orderly-release' }
            options { timeout(time: 10, unit: 'MINUTES') }
            steps {
                deleteDir()
                unstash 'reviewed'
                withCredentials([gitUsernamePassword(credentialsId: 'orderly-gitops-writer', gitToolName: 'Default')]) {
                    sh 'bash orderly-infra/scripts/promote.sh'
                }
                archiveArtifacts artifacts: 'dist/deployed-revision', fingerprint: true
            }
            post { always { deleteDir() } }
        }
    }
}
