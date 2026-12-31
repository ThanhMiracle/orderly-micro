// Only trusted master supplies executable Jenkinsfiles. Limit write credentials to the delivery folder.
folder('orderly-delivery') {
    description('Admin-approved releases to orderly-lab/orderly')
}
def jobs = [
    'orderly-check': 'ci',
    'orderly-develop': 'ci',
    'orderly-delivery/release': 'service'
]
jobs.each { jobName, scriptName ->
    pipelineJob(jobName) {
        description(scriptName == 'ci' ? 'Validation only. No registry or deployment credentials.' :
            'Build from master, freeze the GitOps diff and wait for Jenkins admin approval.')
        if (jobName == 'orderly-check') {
            parameters {
                stringParam('BRANCH', 'develop', 'develop, feature/*, release/* or hotfix/*')
            }
        }
        if (scriptName == 'service') {
            parameters {
                choiceParam('TARGET', ['chart', 'auth', 'cart', 'inventory', 'notifications',
                    'orders', 'payments', 'products', 'shipping', 'web', 'worker', 'all', 'rollback'],
                    'One service, chart only, all images + chart, or restore the previous GitOps tree.')
            }
        }
        definition {
            cpsScm {
                scm {
                    git {
                        remote {
                            url(repositoryUrl)
                            credentials('orderly-git')
                        }
                        branch('refs/heads/master')
                    }
                }
                scriptPath("orderly-infra/jenkins/${scriptName}.Jenkinsfile")
                lightweight(true)
            }
        }
        if (jobName == 'orderly-develop') {
            properties {
                pipelineTriggers {
                    triggers {
                        pollSCM {
                            scmpoll_spec('H/5 * * * *')
                            ignorePostCommitHooks(false)
                        }
                    }
                }
            }
        }
    }
}
