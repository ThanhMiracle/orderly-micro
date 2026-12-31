// Pipeline definition comes from master. Run branch code only on isolated CI workers.
pipeline {
    agent { label 'orderly-ci' }
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timeout(time: 60, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '30'))
    }
    stages {
        stage('Checkout for validation') {
            steps {
                deleteDir()
                script {
                    def branch = env.JOB_BASE_NAME == 'orderly-develop' ? 'develop' : params.BRANCH
                    if (!(branch ==~ /develop|(feature|release|hotfix)\/[A-Za-z0-9][A-Za-z0-9._\/-]*/)) {
                        error('Expected develop, feature/*, release/* or hotfix/*')
                    }
                    env.CI_BRANCH = branch
                    sh 'git check-ref-format "refs/heads/$CI_BRANCH"'
                    def source = checkout(scm: scm, poll: false)
                    def revision = checkout(scm: [
                        $class: 'GitSCM',
                        branches: [[name: "refs/heads/${branch}"]],
                        userRemoteConfigs: [[url: source.GIT_URL, credentialsId: 'orderly-git']]
                    ], poll: env.JOB_BASE_NAME == 'orderly-develop')
                    currentBuild.description = "${branch} @ ${revision.GIT_COMMIT.take(12)}"
                    env.IMAGE_TAG = "check-${revision.GIT_COMMIT}-${env.BUILD_NUMBER}"
                }
            }
        }
        stage('Validate chart and GitOps') {
            steps {
                sh 'bash orderly-infra/scripts/validate.sh'
            }
        }
        stage('Build and test') {
            steps {
                sh 'bash orderly-infra/scripts/check-images.sh'
            }
        }
    }
    post { always { deleteDir() } }
}
