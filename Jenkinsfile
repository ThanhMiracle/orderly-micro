// Run only from protected master. This job provisions pipelines, never releases.
pipeline {
    agent { label 'orderly-release' }
    options {
        disableConcurrentBuilds()
        disableRestartFromStage()
        skipDefaultCheckout(true)
        timeout(time: 10, unit: 'MINUTES')
    }
    stages {
        stage('Seed jobs') {
            steps {
                deleteDir()
                script {
                    def source = checkout scm
                    jobDsl targets: 'orderly-infra/jenkins/jobs.groovy',
                        sandbox: true, failOnMissingPlugin: true,
                        removedJobAction: 'DISABLE', failOnSeedCollision: true,
                        additionalParameters: [repositoryUrl: source.GIT_URL]
                }
            }
        }
    }
}
