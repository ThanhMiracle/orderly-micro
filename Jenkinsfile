// Seed job only. Creating jobs never queues an application build.
pipeline {
    agent { label 'orderly-ci' }
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timeout(time: 10, unit: 'MINUTES')
    }
    parameters {
        choice(name: 'SERVICE', choices: [
            'all', 'auth', 'cart', 'inventory', 'notifications', 'orders',
            'payments', 'products', 'shipping', 'web', 'worker', 'chart'
        ], description: 'Create/update one job, all ten application jobs, or the shared chart job.')
        booleanParam(name: 'AUTO_BUILD', defaultValue: false,
                     description: 'Poll master for changes under the selected service directory.')
    }
    stages {
        stage('Seed jobs') {
            steps {
                deleteDir()
                script {
                    def source = checkout scm
                    jobDsl targets: 'orderly-infra/jenkins/jobs.groovy',
                        sandbox: true, failOnMissingPlugin: true,
                        removedJobAction: 'IGNORE', failOnSeedCollision: true,
                        additionalParameters: [
                            repositoryUrl: source.GIT_URL,
                            selected: params.SERVICE,
                            autoBuild: params.AUTO_BUILD
                        ]
                }
            }
        }
    }
}
