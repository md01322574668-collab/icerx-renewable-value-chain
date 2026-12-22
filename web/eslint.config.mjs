import tseslint from 'typescript-eslint'
import unused from 'eslint-plugin-unused-imports'
export default [
  { ignores: ['dist/**', '.test-build/**', 'node_modules/**'] },
  ...tseslint.configs.recommended,
  { files: ['src/**/*.{ts,tsx}'], plugins: {'unused-imports': unused},
    rules: {'@typescript-eslint/no-unused-vars':'off', 'unused-imports/no-unused-imports':'error',
      'unused-imports/no-unused-vars':['error',{vars:'all',args:'after-used',argsIgnorePattern:'^_',varsIgnorePattern:'^_'}]} }
]
